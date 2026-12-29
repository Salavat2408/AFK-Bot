import asyncio
import os
import time
import random

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup
from dotenv import load_dotenv

load_dotenv()
ALLOWED_IDS = {int(x) for x in os.getenv("ALLOWED_IDS", "").split(",") if x.strip()}
WAIT = 3 * 60      # сколько ждать ответа в режиме авто
PAUSE = 60 * 60    # не чаще раза в час одному человеку
URGENT = ("срочно", "urgent", "shoshilinch")

TEXTS = [
    "Привет! Я виртуальный ассистент, а мой шеф — {name} 😎\n"
    "Шеф сейчас немного занят (или очень убедительно делает вид).\n"
    "Если срочно, лучше позвони.",

    "🤖 Бип-боп. {name} временно вне зоны доступа к здравому смыслу и телефону.\n"
    "Сообщение принято, ответ в пути (пешком).",

    "Это автоответчик. {name} сейчас спасает мир 🦸\n"
    "Ну или обедает. Ответит, как освободится.",

    "Привет! Секретарь на связи 📋\n"
    "Записал тебя в очередь к шефу по имени {name}. Ты в ней самый важный человек!",

    "{name} сейчас не отвечает, зато отвечаю я, и я гораздо вежливее 😌\n"
    "Если пожар, звони 101, а потом шефу.",
]

KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="/занят"),
            KeyboardButton(text="/свободен"),
            KeyboardButton(text="/авто"),
        ],
        [KeyboardButton(text="/кто")],
    ],
    resize_keyboard=True,
)

MODES = {
    "занят": "🔴 Занят: отвечаю сразу.",
    "свободен": "🟢 Свободен: молчу.",
    "авто": "🟡 Авто: отвечаю, если ты молчишь 3 минуты.",
}

dp = Dispatcher()
modes = {}       # режим каждого владельца
pending = {}     # ключ: (владелец, собеседник)
last_reply = {}
missed = {}      # кто ждёт ответа

async def answer_later(message: Message, key, name: str, delay: int):
    await asyncio.sleep(delay)
    try:
        await message.answer(random.choice(TEXTS).format(name=name))
        last_reply[key] = time.time()
    except Exception as error:
        print("Ошибка:", error)
    pending.pop(key, None)


def cancel(key):
    task = pending.pop(key, None)
    if task:
        task.cancel()


@dp.message(Command("id"))
async def show_id(message: Message):
    await message.answer(f"Твой ID: {message.from_user.id}")


@dp.message(Command("start", "занят", "свободен", "авто"), F.from_user.id.in_(ALLOWED_IDS))
async def set_mode(message: Message, command):
    owner = message.from_user.id
    if command.command != "start":
        modes[owner] = command.command
        for key in list(last_reply):
            if key[0] == owner:
                del last_reply[key]
        for key in list(pending):
            if key[0] == owner:
                cancel(key)
    await message.answer(MODES[modes.get(owner, "авто")], reply_markup=KEYBOARD)

@dp.message(Command("кто"), F.from_user.id.in_(ALLOWED_IDS))
async def who(message: Message):
    lines = [
        f"• {name}: сообщений {count}, последнее в {when}"
        for (owner, _), (name, count, when) in missed.items()
        if owner == message.from_user.id
    ]
    await message.answer("\n".join(lines) or "Никто не ждёт ответа 🎉", reply_markup=KEYBOARD)

@dp.business_message()
async def on_message(message: Message, bot: Bot):
    connection = await bot.get_business_connection(message.business_connection_id)
    owner = connection.user.id
    if owner not in ALLOWED_IDS or message.sender_business_bot:
        return

    key = (owner, message.chat.id)

    # владелец сам написал: автоответ не нужен
    if message.from_user.id == owner:
        cancel(key)
        missed.pop(key, None)
        return
    
    text = (message.text or message.caption or "").lower()
    if modes.get(owner, "авто") != "свободен" and any(word in text for word in URGENT):
        try:
            await bot.send_message(
                owner,
                f"🚨 СРОЧНО от {message.from_user.full_name}:\n{message.text or message.caption}",
            )
            await message.answer("🤖 Передал шефу, что это срочно 🚨")
        except Exception as error:
            print("Ошибка:", error)

    mode = modes.get(owner, "авто")
    if mode != "свободен":
        count = missed[key][1] if key in missed else 0
        missed[key] = (message.from_user.full_name, count + 1, time.strftime("%H:%M"))

    if mode == "свободен" or key in pending:
        return
    if time.time() - last_reply.get(key, 0) < PAUSE:
        return

    delay = 0 if mode == "занят" else WAIT
    name = connection.user.first_name
    pending[key] = asyncio.create_task(answer_later(message, key, name, delay))


async def main():
    bot = Bot(token=os.getenv("TOKEN"))
    print("Автоответчик запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())