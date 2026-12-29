import asyncio
import os
import time

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup
from dotenv import load_dotenv

load_dotenv()
OWNER_ID = int(os.getenv("OWNER_ID") or 0)
WAIT = 3 * 60      # сколько ждать твоего ответа в режиме авто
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
    "занят": "🔴 Занят: отвечаю сразу.",
    "свободен": "🟢 Свободен: молчу.",
    "авто": "🟡 Авто: отвечаю, если ты молчишь 3 минуты.",
}

dp = Dispatcher()
mode = "авто"
pending = {}
last_reply = {}


async def answer_later(message: Message, bot: Bot, delay: int):
    chat_id = message.chat.id
    await asyncio.sleep(delay)
    try:
        connection = await bot.get_business_connection(message.business_connection_id)
        await message.answer(TEXT.format(name=connection.user.first_name))
        last_reply[chat_id] = time.time()
    except Exception as error:
        print("Ошибка:", error)
    pending.pop(chat_id, None)


def cancel(chat_id: int):
    task = pending.pop(chat_id, None)
    if task:
        task.cancel()


@dp.message(Command("id"))
async def show_id(message: Message):
    await message.answer(f"Твой ID: {message.from_user.id}")


@dp.message(Command("start", "занят", "свободен", "авто"), F.from_user.id == OWNER_ID)
async def set_mode(message: Message, command):
    global mode
    if command.command != "start":
        mode = command.command
        last_reply.clear()
        for chat_id in list(pending):
            cancel(chat_id)
    await message.answer(MODES[mode], reply_markup=KEYBOARD)


@dp.business_message()
async def on_message(message: Message, bot: Bot):
    chat_id = message.chat.id

    # ты сам написал: автоответ не нужен
    if message.from_user.id != chat_id:
        if not message.sender_business_bot:
            cancel(chat_id)
        return

    if mode == "свободен" or chat_id in pending:
        return
    if time.time() - last_reply.get(chat_id, 0) < PAUSE:
        return

    delay = 0 if mode == "занят" else WAIT
    pending[chat_id] = asyncio.create_task(answer_later(message, bot, delay))


async def main():
    bot = Bot(token=os.getenv("TOKEN"))
    print("Автоответчик запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())