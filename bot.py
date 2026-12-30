import asyncio
import html
import json
import os
import random
import time

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup
from dotenv import load_dotenv

import ai

load_dotenv()
ALLOWED_IDS = {int(x) for x in os.getenv("ALLOWED_IDS", "").split(",") if x.strip()}
WAIT = 3 * 60      # сколько ждать ответа в режиме авто
PAUSE = 60 * 60    # не чаще раза в час одному человеку
URGENT = ("срочно", "urgent", "shoshilinch")

TEXTS = [
    "<i>Привет! Я виртуальный ассистент, а мой шеф — </i>"
    "<tg-spoiler>{name}</tg-spoiler><i>. Сейчас он занят.</i>",

    "🤖 <b>Автоответчик на связи</b>\n"
    "<blockquote>{name} сейчас занят</blockquote>\n"
    "<tg-spoiler>Наверное, опять ест плов 🍚</tg-spoiler>",

    "<code>ERROR 404: {name} не найден</code>\n"
    "<i>Поиски продолжаются. Последний раз его видели у холодильника.</i>",

    "📋 <b>Секретарь {name} слушает</b>\n"
    "Записал тебя в очередь. Перед тобой: <tg-spoiler>сон, чай и ещё чай ☕</tg-spoiler>",

    "🦸 <i>{name} сейчас спасает мир.</i>\n"
    "<blockquote>Если мир подождёт, он ответит раньше.</blockquote>",

    "🐢 <b>Ответ уже в пути!</b>\n"
    "<i>Везёт черепаха. Отправитель: </i><tg-spoiler>{name}</tg-spoiler>",

    "🔐 <b>Секретная информация</b>\n"
    "Шеф по имени {name} сейчас <tg-spoiler>делает вид, что очень занят 😎</tg-spoiler>",
]

BUTTONS = {"🔴 Занят": "занят", "🟢 Свободен": "свободен", "🟡 Авто": "авто"}
WHO = "📋 Кто писал"

KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text=title) for title in BUTTONS],
        [KeyboardButton(text=WHO)],
    ],
    resize_keyboard=True,
)

MODES = {
    "занят": "🔴 Занят: отвечаю сразу.",
    "свободен": "🟢 Свободен: молчу.",
    "авто": "🟡 Авто: отвечаю, если ты молчишь 3 минуты.",
}

MODES_FILE = "modes.json"


def load_modes():
    try:
        with open(MODES_FILE, encoding="utf-8") as file:
            return {int(owner): mode for owner, mode in json.load(file).items()}
    except FileNotFoundError:
        return {}


def save_modes():
    with open(MODES_FILE, "w", encoding="utf-8") as file:
        json.dump(modes, file, ensure_ascii=False)


dp = Dispatcher()
modes = load_modes()     # режим каждого владельца
pending = {}             # ключ: (владелец, собеседник)
last_reply = {}
missed = {}              # кто ждёт ответа


async def answer_later(message: Message, key, name: str, delay: int):
    await asyncio.sleep(delay)
    try:
        text = random.choice(TEXTS).format(name=html.escape(name))
        await message.answer(text, parse_mode="HTML")
        last_reply[key] = time.time()
    except Exception as error:
        print("Ошибка:", error)
    pending.pop(key, None)


def cancel(key):
    task = pending.pop(key, None)
    if task:
        task.cancel()


def apply_mode(owner: int, mode: str):
    modes[owner] = mode
    save_modes()
    ai.clear(owner)
    for key in list(last_reply):
        if key[0] == owner:
            del last_reply[key]
    for key in list(pending):
        if key[0] == owner:
            cancel(key)


@dp.message(Command("id"))
async def show_id(message: Message):
    await message.answer(f"Твой ID: {message.from_user.id}")


@dp.message(Command("start", "занят", "свободен", "авто"), F.from_user.id.in_(ALLOWED_IDS))
@dp.message(F.text.in_(BUTTONS), F.from_user.id.in_(ALLOWED_IDS))
async def set_mode(message: Message):
    owner = message.from_user.id
    action = BUTTONS.get(message.text) or message.text.split()[0].lstrip("/")
    if action != "start":
        apply_mode(owner, action)
    mode = ai.current_mode(owner, modes.get(owner, "авто"))
    await message.answer(MODES[mode], reply_markup=KEYBOARD)


@dp.message(Command("кто"), F.from_user.id.in_(ALLOWED_IDS))
@dp.message(F.text == WHO, F.from_user.id.in_(ALLOWED_IDS))
async def who(message: Message):
    lines = [
        f"• {name}: сообщений {count}, последнее в {when}"
        for (owner, _), (name, count, when) in missed.items()
        if owner == message.from_user.id
    ]
    await message.answer("\n".join(lines) or "Никто не ждёт ответа 🎉", reply_markup=KEYBOARD)


@dp.message(F.text, ~F.text.startswith("/"), F.from_user.id.in_(ALLOWED_IDS))
async def talk(message: Message):
    owner = message.from_user.id
    try:
        data = await ai.understand(message.text)
        reply = data.get("reply") or "Понял."

        if data["action"] == "mode" and data.get("mode") in MODES:
            apply_mode(owner, data["mode"])
        elif data["action"] == "schedule":
            apply_mode(owner, "авто")
            reply = ai.set_schedule(owner, data)

        if data["action"] != "chat":
            mode = ai.current_mode(owner, modes.get(owner, "авто"))
            reply += f"\nСейчас: {MODES[mode]}"
    except Exception as error:
        print("Ошибка:", error)
        reply = "Не получилось разобрать, попробуй ещё раз или нажми кнопку."

    await message.answer(reply, reply_markup=KEYBOARD)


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

    mode = ai.current_mode(owner, modes.get(owner, "авто"))
    if mode == "свободен":
        return

    text = message.text or message.caption or ""
    if any(word in text.lower() for word in URGENT):
        try:
            await bot.send_message(owner, f"🚨 СРОЧНО от {message.from_user.full_name}:\n{text}")
            await message.answer("🤖 Передал шефу, что это срочно 🚨")
        except Exception as error:
            print("Ошибка:", error)

    count = missed[key][1] if key in missed else 0
    missed[key] = (message.from_user.full_name, count + 1, time.strftime("%H:%M"))

    if key in pending or time.time() - last_reply.get(key, 0) < PAUSE:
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