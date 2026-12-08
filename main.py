import telebot
import json
import os
from datetime import datetime, timedelta
from apscheduler.schedulers.background import BackgroundScheduler
from telebot import types

BOT_TOKEN = '9261147846:AAEECMMvTvj9gK9QmKpB2dfRJGcrRujXFWo'
bot = telebot.TeleBot(BOT_TOKEN)

# Храним данные в папке, которая сохраняется при перезапуске
DATA_DIR = os.getenv('DATA_DIR', '/app/data')
os.makedirs(DATA_DIR, exist_ok=True)
DATA_FILE = os.path.join(DATA_DIR, 'pills_data.json')

scheduler = BackgroundScheduler()

# --- РАБОТА С ДАННЫМИ ---
def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"blisters": [], "history": [], "chat_id": None}

def save_data(data):
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# --- ТЕКСТЫ ЭСКАЛАЦИИ ---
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

# --- КЛАВИАТУРЫ ---
def get_main_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add("📊 Статус", "➕ Добавить блистер", "⏰ Настроить время")
    return markup

def get_action_buttons(blister_id):
    markup = types.InlineKeyboardMarkup()
    markup.add(
        types.InlineKeyboardButton("✅ Выпила", callback_data=f"take_{blister_id}"),
        types.InlineKeyboardButton("⏳ Отложить 15м", callback_data=f"snooze_{blister_id}")
    )
    markup.add(types.InlineKeyboardButton("↩️ Ой, случайно", callback_data=f"undo_{blister_id}"))
    return markup

# --- ОБРАБОТЧИКИ КОМАНД ---
@bot.message_handler(commands=['start'])
def send_welcome(message):
    # Запоминаем chat_id, чтобы будильник знал, куда писать
    data = load_data()
    data["chat_id"] = message.chat.id
    save_data(data)
    
    bot.send_message(message.chat.id, "Привет! Я твой цифровой фармацевт.\nИспользуй кнопки ниже.", reply_markup=get_main_menu())

@bot.message_handler(func=lambda m: m.text == "📊 Статус")
def show_status(message):
    data = load_data()
    if not data["blisters"]:
        bot.reply_to(message, "Блистеры не добавлены. Нажми ➕ Добавить блистер.")
        return
    
    text = "📦 Твои блистеры:\n"
    for b in data["blisters"]:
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
        
        data = load_data()
        new_blister = {
            "id": len(data["blisters"]) + 1,
            "name": name,
            "total": count,
            "current": count,
            "hour": 8,
            "minute": 0,
            "reminder_step": 0
        }
        data["blisters"].append(new_blister)
        save_data(data)
        
        setup_alarm(new_blister)
        
        bot.reply_to(message, f"✅ Блистер '{name}' добавлен ({count} шт). Настрой время кнопкой ⏰", reply_markup=get_main_menu())
    except ValueError:
        bot.reply_to(message, "Это не число. Попробуй еще раз.", reply_markup=get_main_menu())

@bot.message_handler(func=lambda m: m.text == "⏰ Настроить время")
def set_time_start(message):
    data = load_data()
    if not data["blisters"]:
        bot.reply_to(message, "Сначала добавь блистер.")
        return
    
    markup = types.InlineKeyboardMarkup()
    for b in data["blisters"]:
        markup.add(types.InlineKeyboardButton(b['name'], callback_data=f"time_{b['id']}"))
    
    bot.send_message(message.chat.id, "Выбери блистер для настройки времени:", reply_markup=markup)

# --- ОБРАБОТЧИКИ КНОПОК (CALLBACK) ---
@bot.callback_query_handler(func=lambda call: call.data.startswith("time_"))
def set_time_callback(call):
    blister_id = int(call.data.split("_")[1])
    msg = bot.send_message(call.message.chat.id, "Напиши время в формате ЧЧ:ММ (например, 20:30)")
    bot.register_next_step_handler(msg, save_time, blister_id)

def save_time(message, blister_id):
    try:
        h, m = map(int, message.text.split(":"))
        if not (0 <= h < 24 and 0 <= m < 60): raise ValueError
        
        data = load_data()
        for b in data["blisters"]:
            if b["id"] == blister_id:
                b["hour"] = h
                b["minute"] = m
                save_data(data)
                setup_alarm(b)
                bot.reply_to(message, f"⏰ Время для '{b['name']}' установлено на {h:02d}:{m:02d}.")
                return
        bot.reply_to(message, "Блистер не найден.")
    except Exception:
        bot.reply_to(message, "Неверный формат. Напиши ЧЧ:ММ (например, 08:00).")

@bot.callback_query_handler(func=lambda call: call.data.startswith("take_"))
def take_pill(call):
    blister_id = int(call.data.split("_")[1])
    data = load_data()
    
    for b in data["blisters"]:
        if b["id"] == blister_id:
            if b["current"] > 0:
                b["current"] -= 1
                b["reminder_step"] = 0
                save_data(data)
                
                data["history"].append({"blister_id": blister_id, "time": datetime.now().timestamp()})
                save_data(data)
                
                bot.edit_message_text(f"✅ Таблетка ({b['name']}) учтена. Осталось: {b['current']}", call.message.chat.id, call.message.message_id)
            else:
                bot.edit_message_text("⚠️ В блистере 0 таблеток. Добавь новый.", call.message.chat.id, call.message.message_id)
            return

@bot.callback_query_handler(func=lambda call: call.data.startswith("snooze_"))
def snooze_pill(call):
    blister_id = int(call.data.split("_")[1])
    data = load_data()
    for b in data["blisters"]:
        if b["id"] == blister_id:
            b["reminder_step"] = 0
            save_data(data)
            bot.edit_message_text(f"⏳ Напоминание отложено на 15 минут.", call.message.chat.id, call.message.message_id)
            scheduler.add_job(send_reminder, 'date', run_date=datetime.now() + timedelta(minutes=15), args=[blister_id, 1])
            return

@bot.callback_query_handler(func=lambda call: call.data.startswith("undo_"))
def undo_pill(call):
    blister_id = int(call.data.split("_")[1])
    data = load_data()
    
    recent = [h for h in data["history"] if h["blister_id"] == blister_id and (datetime.now().timestamp() - h["time"]) < 300]
    
    if recent:
        for b in data["blisters"]:
            if b["id"] == blister_id:
                b["current"] += 1
                save_data(data)
                bot.edit_message_text(f"↩️ Отменила. Вернула таблетку в '{b['name']}'. Осталось: {b['current']}", call.message.chat.id, call.message.message_id)
                data["history"] = [h for h in data["history"] if h not in recent]
                save_data(data)
                return
    else:
        bot.edit_message_text("⚠️ Слишком поздно. Отменить можно только в течение 5 минут после приема.", call.message.chat.id, call.message.message_id)

# --- ЛОГИКА БУДИЛЬНИКА И ВАХТЕРШИ ---
def setup_alarm(blister):
    job_id = f"alarm_{blister['id']}"
    if scheduler.get_job(job_id):
        scheduler.remove_job(job_id)
    
    scheduler.add_job(
        send_reminder, 
        'cron', 
        hour=blister['hour'], 
        minute=blister['minute'], 
        id=job_id, 
        args=[blister['id'], 1],
        replace_existing=True
    )

def send_reminder(blister_id, step):
    data = load_data()
    
    # Берем chat_id из данных. Если его нет — писать некому, выходим.
    chat_id = data.get("chat_id")
    if not chat_id:
        return
    
    for b in data["blisters"]:
        if b["id"] == blister_id:
            if b["current"] <= 0:
                return
            
            if step <= len(ESCALATION_TEXTS):
                text = ESCALATION_TEXTS[step - 1]
                bot.send_message(chat_id, text, reply_markup=get_action_buttons(blister_id))
                
                if step < len(ESCALATION_TEXTS):
                    scheduler.add_job(
                        send_reminder, 
                        'date', 
                        run_date=datetime.now() + timedelta(minutes=15), 
                        args=[blister_id, step + 1]
                    )
            return

# --- ЗАПУСК ---
if __name__ == '__main__':
    data = load_data()
    for b in data["blisters"]:
        setup_alarm(b)
    
    scheduler.start()
    print("Бот и планировщик запущены.")
    bot.infinity_polling()
