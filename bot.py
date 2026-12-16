import asyncio
import logging
import os
import random
import sqlite3
import uuid
from datetime import datetime, timezone

from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import Message, MessageReactionUpdated
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()}
GROUP_ID = int(os.getenv("GROUP_ID", "0") or 0)
DB_PATH = os.getenv("DATABASE_PATH", "engagement_tests.sqlite3")

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("engagement-test-bot")
dp = Dispatcher()


def db():
    con = sqlite3.connect(DB_PATH)
    con.execute("""CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY AUTOINCREMENT, campaign TEXT NOT NULL,
        kind TEXT NOT NULL, actor TEXT NOT NULL, target TEXT NOT NULL,
        detail TEXT NOT NULL, simulated INTEGER NOT NULL, created_at TEXT NOT NULL
    )""")
    con.execute("""CREATE TABLE IF NOT EXISTS real_reactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER NOT NULL,
        message_id INTEGER NOT NULL, user_id INTEGER, old_reaction TEXT,
        new_reaction TEXT, created_at TEXT NOT NULL
    )""")
    con.commit()
    return con


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def record(campaign, kind, actor, target, detail):
    with db() as con:
        con.execute(
            "INSERT INTO events(campaign,kind,actor,target,detail,simulated,created_at) VALUES(?,?,?,?,?,?,?)",
            (campaign, kind, actor, target, detail, 1, datetime.now(timezone.utc).isoformat())
        )


def reaction_names(items):
    return ",".join(getattr(x, "emoji", None) or getattr(x, "type", "custom") for x in items) or "none"


@dp.message(Command("start"))
async def start(message: Message):
    if not message.from_user or not is_admin(message.from_user.id):
        await message.answer("This is an administrator-only testing bot.")
        return
    await message.answer(
        "Telegram Engagement Test Lab\n\n"
        "Generated votes/reactions are virtual test records. They do NOT change Telegram polls or add real reactions.\n\n"
        "/simulate_poll <count> <option-count> — create virtual poll votes\n"
        "/simulate_reactions <count> <emoji> — create virtual reaction events\n"
        "/users <count> — create virtual test identities\n"
        "/report — show test totals\n/help — show commands"
    )


@dp.message(Command("help"))
async def help_cmd(message: Message):
    await start(message)


@dp.message(Command("simulate_poll"))
async def simulate_poll(message: Message):
    if not message.from_user or not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split()
    if len(parts) != 3:
        await message.answer("Usage: /simulate_poll 100 4")
        return
    try:
        count, options = int(parts[1]), int(parts[2])
        if not 1 <= count <= 10000 or not 2 <= options <= 10:
            raise ValueError
    except ValueError:
        await message.answer("Use 1–10000 votes and 2–10 options.")
        return
    campaign = "poll-" + uuid.uuid4().hex[:8]
    distribution = [0] * options
    for i in range(count):
        choice = random.randrange(options)
        distribution[choice] += 1
        record(campaign, "poll_vote", f"virtual-user-{i+1:05d}", "test-poll", f"option={choice+1}")
    summary = "\n".join(f"Option {i+1}: {n}" for i, n in enumerate(distribution))
    await message.answer(
        f"SIMULATION ONLY — campaign {campaign}\nGenerated {count} virtual votes.\n{summary}\n"
        "No Telegram poll was voted on."
    )


@dp.message(Command("simulate_reactions"))
async def simulate_reactions(message: Message):
    if not message.from_user or not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) != 3:
        await message.answer("Usage: /simulate_reactions 75 👍")
        return
    try:
        count, emoji = int(parts[1]), parts[2].strip()
        if not 1 <= count <= 10000 or not emoji or len(emoji) > 32:
            raise ValueError
    except ValueError:
        await message.answer("Use a count from 1–10000 and one emoji.")
        return
    campaign = "react-" + uuid.uuid4().hex[:8]
    for i in range(count):
        record(campaign, "reaction", f"virtual-user-{i+1:05d}", "test-message", emoji)
    await message.answer(
        f"SIMULATION ONLY — campaign {campaign}\nGenerated {count} virtual {emoji} events.\n"
        "No Telegram reactions were added."
    )


@dp.message(Command("users"))
async def virtual_users(message: Message):
    if not message.from_user or not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split()
    if len(parts) != 2:
        await message.answer("Usage: /users 50")
        return
    try:
        count = int(parts[1])
        if not 1 <= count <= 5000:
            raise ValueError
    except ValueError:
        await message.answer("Choose 1–5000 virtual users.")
        return
    campaign = "users-" + uuid.uuid4().hex[:8]
    for i in range(count):
        record(campaign, "virtual_user", f"virtual-user-{i+1:05d}", "identity-pool",
               f"synthetic_id={uuid.uuid4().hex[:12]}")
    await message.answer(f"Created {count} virtual identities in {campaign}. They are not Telegram accounts.")


@dp.message(Command("report"))
async def report(message: Message):
    if not message.from_user or not is_admin(message.from_user.id):
        return
    with db() as con:
        rows = con.execute("SELECT kind, COUNT(*) FROM events GROUP BY kind ORDER BY kind").fetchall()
        real_count = con.execute("SELECT COUNT(*) FROM real_reactions").fetchone()[0]
    simulated = "\n".join(f"• {kind}: {count}" for kind, count in rows) or "No simulation events yet."
    await message.answer(
        "Engagement Test Report\n\nSIMULATED DATA\n" + simulated +
        f"\n\nREAL REACTION UPDATES OBSERVED: {real_count}\n"
        "Real updates are observations only; they are not generated by this bot."
    )


@dp.message_reaction()
async def observe_reaction(update: MessageReactionUpdated):
    if GROUP_ID and update.chat.id != GROUP_ID:
        return
    old_value, new_value = reaction_names(update.old_reaction), reaction_names(update.new_reaction)
    user_id = update.user.id if update.user else None
    with db() as con:
        con.execute(
            "INSERT INTO real_reactions(chat_id,message_id,user_id,old_reaction,new_reaction,created_at) VALUES(?,?,?,?,?,?)",
            (update.chat.id, update.message_id, user_id, old_value, new_value,
             datetime.now(timezone.utc).isoformat())
        )


async def main():
    if not TOKEN:
        raise RuntimeError("Set BOT_TOKEN in your .env file.")
    if not ADMIN_IDS:
        raise RuntimeError("Set at least one numeric Telegram user ID in ADMIN_IDS.")
    db().close()
    bot = Bot(TOKEN)
    await dp.start_polling(bot, allowed_updates=["message", "message_reaction"])


if __name__ == "__main__":
    asyncio.run(main())
