import telebot
import json
import os

BOT_TOKEN = '9261147846:AAEECMMvTvj9gK9QmKpB2dfRJGcrRujXFWo'
bot = telebot.TeleBot(BOT_TOKEN)

DATA_FILE = 'pills_data.json'

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"blister_total": 14, "blister_current": 14}

def save_data(data):
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f)

@bot.message_handler(commands=['start'])
def send_welcome(message):
    data = load_data()
    bot.reply_to(message, f"Привет! Я твоя цифровая таблетница.\nВ блистере сейчас: {data['blister_current']} из {data['blister_total']} таблеток.\n\nИспользуй кнопки ниже, чтобы отметить прием.")
    show_menu(message)

def show_menu(message):
    from telebot import types
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    btn1 = types.KeyboardButton("☀️ Выпила утром")
    btn2 = types.KeyboardButton("🌙 Выпила вечером")
    btn3 = types.KeyboardButton("📊 Статус блистера")
    markup.add(btn1, btn2, btn3)
    bot.send_message(message.chat.id, "Выбери действие:", reply_markup=markup)

@bot.message_handler(func=lambda message: message.text == "☀️ Выпила утром")
def take_morning(message):
    process_pill(message, "утром")

@bot.message_handler(func=lambda message: message.text == "🌙 Выпила вечером")
def take_evening(message):
    process_pill(message, "вечером")

@bot.message_handler(func=lambda message: message.text == "📊 Статус блистера")
def check_status(message):
    data = load_data()
    bot.reply_to(message, f"📦 В блистере осталось: {data['blister_current']} из {data['blister_total']} таблеток.\nСверь с физическим блистером. Если цифры совпадают — ты молодец.")

def process_pill(message, time_of_day):
    data = load_data()
    if data['blister_current'] > 0:
        data['blister_current'] -= 1
        save_data(data)
        bot.reply_to(message, f"✅ Принято. Таблетка {time_of_day} учтена.\nОсталось в блистере: {data['blister_current']} шт.")
        if data['blister_current'] == 0:
            bot.reply_to(message, "⚠️ Внимание! Счетчик на нуле. Пора доставать новый блистер и обновлять данные командой /reset")
    else:
        bot.reply_to(message, "⚠️ Счетчик уже на нуле. Проверь физический блистер или обнули счетчик командой /reset")

@bot.message_handler(commands=['reset'])
def reset_blister(message):
    data = {"blister_total": 14, "blister_current": 14}
    save_data(data)
    bot.reply_to(message, "🔄 Счетчик обновлен: 14 таблеток. Сверь с новым блистером.")

print("Бот запущен и ждет команд...")
bot.polling(none_stop=True)
