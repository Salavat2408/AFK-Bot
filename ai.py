import json
import os
import re
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from google import genai

load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_KEY"))
MODEL = "gemini-3.5-flash-lite"
TASHKENT = timezone(timedelta(hours=5))
FILE = "schedules.json"
FORMAT = "%Y-%m-%d %H:%M"

PROMPT = """Ты помощник-автоответчик в Telegram. Сейчас {now} (Ташкент).
Владелец пишет тебе: "{text}"
Ответь только JSON:
{{"action": "schedule" или "mode" или "chat",
"mode": "занят", "свободен", "авто" или null,
"start": "ГГГГ-ММ-ДД ЧЧ:ММ" или null,
"end": "ГГГГ-ММ-ДД ЧЧ:ММ" или null,
"repeat": "нет", "каждый день" или "будни",
"reply": "короткий дружелюбный ответ на языке владельца"}}
schedule: владелец называет время, когда он занят. Если начало не названо, это сейчас.
mode: просит сменить режим без указания времени.
chat: всё остальное."""

try:
    with open(FILE, encoding="utf-8") as file:
        schedules = json.load(file)
except FileNotFoundError:
    schedules = {}


def save():
    with open(FILE, "w", encoding="utf-8") as file:
        json.dump(schedules, file, ensure_ascii=False)


def clear(owner: int):
    if schedules.pop(str(owner), None):
        save()


def current_mode(owner: int, manual: str) -> str:
    plan = schedules.get(str(owner))
    if not plan:
        return manual

    now = datetime.now(TASHKENT).replace(tzinfo=None)
    start = datetime.strptime(plan["start"], FORMAT)
    end = datetime.strptime(plan["end"], FORMAT)

    if plan["repeat"] == "нет":
        if now >= end:
            clear(owner)
            return manual
        return "занят" if now >= start else manual

    if plan["repeat"] == "будни" and now.weekday() >= 5:
        return manual
    a, b, t = start.time(), end.time(), now.time()
    inside = a <= t < b if a < b else (t >= a or t < b)
    return "занят" if inside else manual


async def understand(text: str) -> dict:
    now = datetime.now(TASHKENT).strftime(FORMAT)
    answer = await client.aio.interactions.create(
        model=MODEL,
        input=PROMPT.format(now=now, text=text),
        store=False,
    )
    return json.loads(re.search(r"\{.*\}", answer.output_text, re.DOTALL).group())


def set_schedule(owner: int, data: dict) -> str:
    start = datetime.strptime(data["start"], FORMAT)
    end = datetime.strptime(data["end"], FORMAT)
    repeat = data.get("repeat") or "нет"
    schedules[str(owner)] = {"start": data["start"], "end": data["end"], "repeat": repeat}
    save()
    extra = "" if repeat == "нет" else f" ({repeat})"
    return f"Хорошо, буду отвечать за тебя с {start:%H:%M} до {end:%H:%M}{extra}."