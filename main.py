import telebot
import json
import os
from datetime import datetime, timedelta
from apscheduler.schedulers.background import BackgroundScheduler
from telebot import types

BOT_TOKEN = '9261147846:AAEGcmpLGHL_cMbnNZin8Jt4pLZJjlTzaJo'
bot = telebot.TeleBot(BOT_TOKEN)

DATA_DIR = os.getenv('DATA_DIR', '/app/data')
os.makedirs(DATA_DIR, exist_ok=True)
DATA_FILE = os.path.join(DATA_DIR, 'pills_data.json')

scheduler = BackgroundScheduler()

def load_all_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}

def save_all_data(data):
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def get_user_data(chat_id):
    all_data = load_all_data()
    user_id = str(chat_id)
    if user_id not in all_data:
        all_data[user_id] = {"blisters": [], "history": []}
        save_all_data(all_data)
    return all_data[user_id]

def save_user_data(chat_id, user_data):
    all_data = load_all_data()
    all_data[str(chat_id)] = user_data
    save_all_data(all_data)

ESCALATION_TEXTS = [
    "Дед, пей таблетки. Время пришло.",
    "Ты там живая? Таблетка сама себя не выпьет.",
    "Я не буду повторять... хотя нет, буду. Пей.",
    "Дед, заебал. Выпей уже.",
    "Не беси меня. Пей таблетку.",
    "Я серьезно. Открывай блистер.",
    "Последнее китайское предупреждение.",
    "Ой всё."
]

def get_main_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add("📊 Статус", "➕ Добавить блистер", "⏰ Настроить время")
    return markup

def get_action_buttons(blister_id):
    markup = types.InlineKeyboardMarkup()
    markup.add(
        types.InlineKeyboardButton("✅ Готово", callback_data=f"take_{blister_id}"),
        types.InlineKeyboardButton("⏳ Отложить 15м", callback_data=f"snooze_{blister_id}")
    )
    markup.add(types.InlineKeyboardButton("↩️ Ой, случайно", callback_data=f"undo_{blister_id}"))
    return markup

def get_undo_button(blister_id):
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("↩️ Ой, случайно", callback_data=f"undo_{blister_id}"))
    return markup

@bot.message_handler(commands=['start'])
def send_welcome(message):
    get_user_data(message.chat.id)
    bot.send_message(message.chat.id, "Привет! Я твой цифровой фармацевт.\nИспользуй кнопки ниже.", reply_markup=get_main_menu())

@bot.message_handler(func=lambda m: m.text == "📊 Статус")
def show_status(message):
    user_data = get_user_data(message.chat.id)
    if not user_data["blisters"]:
        bot.reply_to(message, "Блистеры не добавлены. Нажми ➕ Добавить блистер.")
        return
    text = "📦 Твои блистеры:\n"
    for b in user_data["blisters"]:
        text += f"• {b['name']}: {b['current']}/{b['total']} (время: {b['hour']:02d}:{b['minute']:02d})\n"
    bot.reply_to(message, text)

@bot.message_handler(func=lambda m: m.text == "➕ Добавить блистер")
def add_blister_start(message):
    msg = bot.send_message(message.chat.id, "Как назовем блистер? (например: Утро, Вечер, Витамины)")
    bot.register_next_step_handler(msg, add_blister_name)

def add_blister_name(message):
    name = message.text
    msg = bot.send_message(message.chat.id, f"Принято: {name}. Сколько таблеток в блистере? Напиши число.")
    bot.register_next_step_handler(msg, add_blister_count, name)

def add_blister_count(message, name):
    try:
        count = int(message.text)
        if count <= 0: raise ValueError
        user_data = get_user_data(message.chat.id)
        new_blister = {
            "id": len(user_data["blisters"]) + 1,
            "name": name,
            "total": count,
            "current": count,
            "hour": 8,
            "minute": 0,
            "reminder_step": 0
        }
        user_data["blisters"].append(new_blister)
        save_user_data(message.chat.id, user_data)
        setup_alarm(message.chat.id, new_blister)
        bot.reply_to(message, f"✅ Блистер '{name}' добавлен ({count} шт). Настрой время кнопкой ⏰", reply_markup=get_main_menu())
    except ValueError:
        bot.reply_to(message, "Это не число. Попробуй еще раз.", reply_markup=get_main_menu())

@bot.message_handler(func=lambda m: m.text == "⏰ Настроить время")
def set_time_start(message):
    user_data = get_user_data(message.chat.id)
    if not user_data["blisters"]:
        bot.reply_to(message, "Сначала добавь блистер.")
        return
    markup = types.InlineKeyboardMarkup()
    for b in user_data["blisters"]:
        markup.add(types.InlineKeyboardButton(b['name'], callback_data=f"time_{b['id']}"))
    bot.send_message(message.chat.id, "Выбери блистер для настройки времени:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("time_"))
def set_time_callback(call):
    blister_id = int(call.data.split("_")[1])
    msg = bot.send_message(call.message.chat.id, "Напиши время в формате ЧЧ:ММ (например, 20:30)")
    bot.register_next_step_handler(msg, save_time, blister_id)

def save_time(message, blister_id):
    try:
        h, m = map(int, message.text.split(":"))
        if not (0 <= h < 24 and 0 <= m < 60): raise ValueError
        user_data = get_user_data(message.chat.id)
        for b in user_data["blisters"]:
            if b["id"] == blister_id:
                b["hour"] = h
                b["minute"] = m
                save_user_data(message.chat.id, user_data)
                setup_alarm(message.chat.id, b)
                bot.reply_to(message, f"⏰ Время для '{b['name']}' установлено на {h:02d}:{m:02d}.")
                return
        bot.reply_to(message, "Блистер не найден.")
    except Exception:
        bot.reply_to(message, "Неверный формат. Напиши ЧЧ:ММ (например, 08:00).")

@bot.callback_query_handler(func=lambda call: call.data.startswith("take_"))
def take_pill(call):
    blister_id = int(call.data.split("_")[1])
    chat_id = call.message.chat.id
    user_data = get_user_data(chat_id)
    for b in user_data["blisters"]:
        if b["id"] == blister_id:
            if b["current"] > 0:
                b["current"] -= 1
                b["reminder_step"] = 0
                user_data["history"].append({"blister_id": blister_id, "time": datetime.now().timestamp()})
                save_user_data(chat_id, user_data)
                
                jobs_to_remove = [job for job in scheduler.get_jobs() if job.id.startswith(f"alarm_{chat_id}_{blister_id}")]
                for job in jobs_to_remove:
                    scheduler.remove_job(job.id)
                
                # Оставляем только кнопку отмены
                bot.edit_message_text(
                    f"✅ Принято ({b['name']}). Осталось: {b['current']}", 
                    chat_id, call.message.message_id, 
                    reply_markup=get_undo_button(blister_id)
                )
            else:
                bot.edit_message_text("⚠️ В блистере 0 таблеток. Добавь новый.", chat_id, call.message.message_id)
            return

@bot.callback_query_handler(func=lambda call: call.data.startswith("snooze_"))
def snooze_pill(call):
    blister_id = int(call.data.split("_")[1])
    chat_id = call.message.chat.id
    user_data = get_user_data(chat_id)
    for b in user_data["blisters"]:
        if b["id"] == blister_id:
            b["reminder_step"] = 0
            save_user_data(chat_id, user_data)
            bot.edit_message_text(f"⏳ Напоминание отложено на 15 минут.", chat_id, call.message.message_id)
            scheduler.add_job(send_reminder, 'date', run_date=datetime.now() + timedelta(minutes=15), args=[chat_id, blister_id, 1])
            return

@bot.callback_query_handler(func=lambda call: call.data.startswith("undo_"))
def undo_pill(call):
    blister_id = int(call.data.split("_")[1])
    chat_id = call.message.chat.id
    user_data = get_user_data(chat_id)
    recent = [h for h in user_data["history"] if h["blister_id"] == blister_id and (datetime.now().timestamp() - h["time"]) < 300]
    if recent:
        for b in user_data["blisters"]:
            if b["id"] == blister_id:
                b["current"] += 1
                save_user_data(chat_id, user_data)
                # Убираем кнопку после отмены
                bot.edit_message_text(
                    f"↩️ Отменила. Вернула таблетку в '{b['name']}'. Осталось: {b['current']}", 
                    chat_id, call.message.message_id
                )
                user_data["history"] = [h for h in user_data["history"] if h not in recent]
                save_user_data(chat_id, user_data)
                return
    else:
        bot.edit_message_text("⚠️ Слишком поздно. Отменить можно только в течение 5 минут после приема.", chat_id, call.message.message_id)

def setup_alarm(chat_id, blister):
    job_id = f"alarm_{chat_id}_{blister['id']}"
    if scheduler.get_job(job_id):
        scheduler.remove_job(job_id)
    
    utc_hour = (blister['hour'] - 3) % 24
    
    scheduler.add_job(
        send_reminder, 'cron', hour=utc_hour, minute=blister['minute'], 
        id=job_id, args=[chat_id, blister['id'], 1], replace_existing=True
    )

def send_reminder(chat_id, blister_id, step):
    user_data = get_user_data(chat_id)
    for b in user_data["blisters"]:
        if b["id"] == blister_id:
            if b["current"] <= 0:
                return
            if step <= len(ESCALATION_TEXTS):
                text = ESCALATION_TEXTS[step - 1]
                bot.send_message(chat_id, text, reply_markup=get_action_buttons(blister_id))
                if step < len(ESCALATION_TEXTS):
                    scheduler.add_job(
                        send_reminder, 'date', run_date=datetime.now() + timedelta(minutes=15), 
                        args=[chat_id, blister_id, step + 1]
                    )
            return

if __name__ == '__main__':
    all_data = load_all_data()
    for chat_id, user_data in all_data.items():
        for b in user_data["blisters"]:
            setup_alarm(int(chat_id), b)
    scheduler.start()
    print("Бот и планировщик запущены.")
    bot.infinity_polling()
