import telebot
import json
import os
import logging
from datetime import datetime, timedelta
from apscheduler.schedulers.background import BackgroundScheduler
from telebot import types

BOT_TOKEN = '9261147846:AAEGcmpLGHL_cMbnNZin8Jt4pLZJjlTzaJo'
bot = telebot.TeleBot(BOT_TOKEN)

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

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
    "Ау? Таблетка сама себя не выпьет.",
    "Я не буду повторять... хотя нет, буду. Пей.",
    "Дед, заебал. Выпей уже.",
    "Не беси меня. Пей таблетку.",
    "Я серьезно. Открывай блистер.",
    "Последнее китайское предупреждение.",
    "Ой всё."
]

def get_main_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add("📊 Статус", "➕ Добавить блистер", "⏰ Настроить время", "🗑 Удалить блистер")
    return markup

def get_action_buttons(blister_id):
    markup = types.InlineKeyboardMarkup()
    markup.add(
        types.InlineKeyboardButton("✅ Готово", callback_data=f"take_{blister_id}"),
        types.InlineKeyboardButton("⏳ Отложить 15м", callback_data=f"snooze_{blister_id}")
    )
    return markup

def get_confirm_buttons(blister_id):
    markup = types.InlineKeyboardMarkup()
    markup.add(
        types.InlineKeyboardButton("✅ Подтвердить", callback_data=f"confirm_{blister_id}"),
        types.InlineKeyboardButton("↩️ Ой, случайно", callback_data=f"cancel_take_{blister_id}")
    )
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
        max_id = max([b["id"] for b in user_data["blisters"]], default=0)
        new_blister = {
            "id": max_id + 1,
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

@bot.message_handler(func=lambda m: m.text == "🗑 Удалить блистер")
def delete_blister_start(message):
    user_data = get_user_data(message.chat.id)
    if not user_data["blisters"]:
        bot.reply_to(message, "Нечего удалять.", reply_markup=get_main_menu())
        return
    markup = types.InlineKeyboardMarkup()
    for b in user_data["blisters"]:
        markup.add(types.InlineKeyboardButton(f"🗑 {b['name']}", callback_data=f"del_{b['id']}"))
    bot.send_message(message.chat.id, "Какой блистер удалить?", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("del_") and not call.data.startswith("del_yes_"))
def delete_blister_confirm(call):
    blister_id = int(call.data.split("_")[1])
    user_data = get_user_data(call.message.chat.id)
    name = ""
    for b in user_data["blisters"]:
        if b["id"] == blister_id:
            name = b["name"]
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("Да, удалить", callback_data=f"del_yes_{blister_id}"))
    markup.add(types.InlineKeyboardButton("Нет, отмена", callback_data="cancel_del"))
    bot.edit_message_text(f"Точно удалить блистер '{name}'?", call.message.chat.id, call.message.message_id, reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("del_yes_"))
def delete_blister_execute(call):
    blister_id = int(call.data.split("_")[2])
    chat_id = call.message.chat.id
    user_data = get_user_data(chat_id)
    user_data["blisters"] = [b for b in user_data["blisters"] if b["id"] != blister_id]
    save_user_data(chat_id, user_data)
    cancel_escalation_only(chat_id, blister_id)
    bot.edit_message_text("🗑 Блистер удален.", chat_id, call.message.message_id)

@bot.callback_query_handler(func=lambda call: call.data == "cancel_del")
def cancel_delete(call):
    bot.edit_message_text("Удаление отменено.", call.message.chat.id, call.message.message_id)

@bot.callback_query_handler(func=lambda call: call.data.startswith("take_"))
def take_pill_step1(call):
    blister_id = int(call.data.split("_")[1])
    chat_id = call.message.chat.id
    user_data = get_user_data(chat_id)
    for b in user_data["blisters"]:
        if b["id"] == blister_id:
            bot.edit_message_text(
                f"Учтем таблетку ({b['name']})? Осталось: {b['current']}", 
                chat_id, call.message.message_id, 
                reply_markup=get_confirm_buttons(blister_id)
            )
            return

@bot.callback_query_handler(func=lambda call: call.data.startswith("confirm_"))
def take_pill_step2(call):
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
                cancel_escalation_only(chat_id, blister_id)
                bot.edit_message_text(f"✅ Принято ({b['name']}). Осталось: {b['current']}", chat_id, call.message.message_id)
            else:
                bot.edit_message_text("⚠️ В блистере 0 таблеток.", chat_id, call.message.message_id)
            return

@bot.callback_query_handler(func=lambda call: call.data.startswith("cancel_take_"))
def cancel_take_pill(call):
    blister_id = int(call.data.split("_")[2])
    chat_id = call.message.chat.id
    bot.edit_message_text(
        "Ок, отменила. Жду действия.", 
        chat_id, call.message.message_id, 
        reply_markup=get_action_buttons(blister_id)
    )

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

def cancel_escalation_only(chat_id, blister_id):
    """Отменяет только отложенные напоминания, не трогая основной будильник"""
    for job in scheduler.get_jobs():
        if hasattr(job, 'args') and len(job.args) >= 2:
            if job.args[0] == chat_id and job.args[1] == blister_id:
                if not job.id.startswith(f"alarm_{chat_id}_{blister_id}"):
                    scheduler.remove_job(job.id)

def setup_alarm(chat_id, blister):
    job_id = f"alarm_{chat_id}_{blister['id']}"
    if scheduler.get_job(job_id):
        scheduler.remove_job(job_id)
    utc_hour = (blister['hour'] - 3) % 24
    scheduler.add_job(
        send_reminder, 'cron', hour=utc_hour, minute=blister['minute'], 
        id=job_id, args=[chat_id, blister['id'], 1], replace_existing=True
    )
    logger.info(f"Будильник установлен: chat_id={chat_id}, blister_id={blister['id']}, время={utc_hour}:{blister['minute']} UTC")

def send_reminder(chat_id, blister_id, step):
    try:
        logger.info(f"Напоминание: chat_id={chat_id}, blister_id={blister_id}, step={step}")
        user_data = get_user_data(chat_id)
        for b in user_data["blisters"]:
            if b["id"] == blister_id:
                if b["current"] <= 0:
                    logger.info("Таблетки закончились")
                    return
                if step <= len(ESCALATION_TEXTS):
                    text = ESCALATION_TEXTS[step - 1]
                    bot.send_message(chat_id, text, reply_markup=get_action_buttons(blister_id))
                    logger.info(f"Отправлено: {text}")
                    if step < len(ESCALATION_TEXTS):
                        scheduler.add_job(
                            send_reminder, 'date', run_date=datetime.now() + timedelta(minutes=15), 
                            args=[chat_id, blister_id, step + 1]
                        )
                return
    except Exception as e:
        logger.error(f"Ошибка: {e}")

if __name__ == '__main__':
    all_data = load_all_data()
    logger.info(f"Пользователей: {len(all_data)}")
    for chat_id, user_data in all_data.items():
        for b in user_data["blisters"]:
            setup_alarm(int(chat_id), b)
    scheduler.start()
    logger.info("Бот запущен")
    bot.infinity_polling()
