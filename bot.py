import asyncio
import os
import time
from datetime import datetime, timedelta, timezone

from aiogram import Bot, Dispatcher
from aiogram.types import Message
from dotenv import load_dotenv

load_dotenv()
TASHKENT = timezone(timedelta(hours=5))
dp = Dispatcher()
last_reply = {}


def auto_text():
    now = datetime.now(TASHKENT)
    if now.hour >= 22 or now.hour < 6:
        return "🤖 Автоответ: я уже сплю, отвечу утром."
    if now.weekday() < 5 and 10 <= now.hour < 19:
        return "🤖 Автоответ: я на работе, отвечу после 19:00."
    return None


@dp.business_message()
async def reply(message: Message):
    # свои сообщения пропускаем
    if message.from_user.id != message.chat.id:
        return

    text = auto_text()
    if not text:
        return

    # не чаще раза в час одному человеку
    if time.time() - last_reply.get(message.chat.id, 0) < 3600:
        return

    await message.answer(text)
    last_reply[message.chat.id] = time.time()


async def main():
    bot = Bot(token=os.getenv("TOKEN"))
    print("Автоответчик запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())