import asyncio
import os
import time

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup
from dotenv import load_dotenv

load_dotenv()
OWNER_ID = int(os.getenv("OWNER_ID") or 0)
ACTIVE = 5 * 60    # столько после твоего сообщения считаем, что вы общаетесь
PAUSE = 60 * 60    # не чаще раза в час одному человеку

TEXT = (
    "Привет! Я виртуальный ассистент, а мой шеф — {name} 😎\n"
    "Шеф сейчас немного занят (или очень убедительно делает вид), "
    "поэтому ответить не может.\n"
    "Если что-то срочное, лучше позвони. Если прям пожар, то сначала 101 🚒"
)

KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[[
        KeyboardButton(text="/занят"),
        KeyboardButton(text="/свободен"),
        KeyboardButton(text="/авто"),
    ]],
    resize_keyboard=True,
)

MODES = {
    "занят": "🔴 Занят: отвечаю всем друзьям.",
    "свободен": "🟢 Свободен: молчу.",
    "авто": "🟡 Авто: отвечаю, если ты не писал в этот чат 5 минут.",
}

dp = Dispatcher()
mode = "авто"
last_owner = {}
last_reply = {}


@dp.message(Command("id"))
async def show_id(message: Message):
    await message.answer(f"Твой ID: {message.from_user.id}")


@dp.message(Command("start", "занят", "свободен", "авто"), F.from_user.id == OWNER_ID)
async def set_mode(message: Message, command):
    global mode
    if command.command != "start":
        mode = command.command
        last_reply.clear()
    await message.answer(MODES[mode], reply_markup=KEYBOARD)


@dp.business_message()
async def on_message(message: Message, bot: Bot):
    chat_id = message.chat.id

    # твоё сообщение (ответы самого бота не считаем)
    if message.from_user.id != chat_id:
        if not message.sender_business_bot:
            last_owner[chat_id] = time.time()
        return

    if mode == "свободен":
        return
    if mode == "авто" and time.time() - last_owner.get(chat_id, 0) < ACTIVE:
        return  # вы сейчас переписываетесь
    if time.time() - last_reply.get(chat_id, 0) < PAUSE:
        return

    last_reply[chat_id] = time.time()
    connection = await bot.get_business_connection(message.business_connection_id)
    await message.answer(TEXT.format(name=connection.user.first_name))


async def main():
    bot = Bot(token=os.getenv("TOKEN"))
    print("Автоответчик запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())