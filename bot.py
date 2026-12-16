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
    con.execute("""CREATE TABLE IF NOT EXISTS chat_targets (
        chat_id INTEGER PRIMARY KEY, title TEXT NOT NULL, chat_type TEXT NOT NULL,
        added_at TEXT NOT NULL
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


def get_targets(selector="all"):
    with db() as con:
        if selector == "all":
            rows = con.execute("SELECT chat_id,title,chat_type FROM chat_targets ORDER BY title").fetchall()
        else:
            try:
                chat_id = int(selector)
            except ValueError:
                return []
            rows = con.execute(
                "SELECT chat_id,title,chat_type FROM chat_targets WHERE chat_id=?", (chat_id,)
            ).fetchall()
    return rows


def reaction_names(items):
    return ",".join(getattr(x, "emoji", None) or str(getattr(x, "type", "custom")) for x in items) or "none"


@dp.message(Command("start"))
async def start(message: Message):
    if not message.from_user or not is_admin(message.from_user.id):
        await message.answer("This is an administrator-only testing bot.")
        return
    await message.answer(
        "Telegram Engagement Test Lab\n\n"
        "SIMULATION ONLY: generated votes and reactions are stored as virtual records. "
        "They do not change Telegram polls or posts.\n\n"
        "/add_target <chat_id> <name> — register a group/channel for separate test reporting\n"
        "/targets — list registered test targets\n"
        "/simulate_poll <count> <options> [chat_id|all] — virtual poll votes\n"
        "/simulate_reactions <count> <emoji> [chat_id|all] — virtual reactions\n"
        "/users <count> — create virtual test identities\n"
        "/report — show totals by target\n/help — show commands"
    )


@dp.message(Command("help"))
async def help_cmd(message: Message):
    await start(message)


@dp.message(Command("add_target"))
async def add_target(message: Message):
    if not message.from_user or not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) != 3:
        await message.answer("Usage: /add_target -1001234567890 My Channel")
        return
    try:
        chat_id = int(parts[1])
        title = parts[2].strip()
        if not title or len(title) > 100:
            raise ValueError
    except ValueError:
        await message.answer("Provide a numeric chat ID and a name up to 100 characters.")
        return
    with db() as con:
        con.execute(
            "INSERT INTO chat_targets(chat_id,title,chat_type,added_at) VALUES(?,?,?,?) "
            "ON CONFLICT(chat_id) DO UPDATE SET title=excluded.title",
            (chat_id, title, "group_or_channel", datetime.now(timezone.utc).isoformat())
        )
    await message.answer(
        f"Registered {title} ({chat_id}) as a simulation target. "
        "This only labels local test records; it does not post or change engagement in that chat."
    )


@dp.message(Command("targets"))
async def targets_cmd(message: Message):
    if not message.from_user or not is_admin(message.from_user.id):
        return
    rows = get_targets()
    if not rows:
        await message.answer("No targets registered. Add one with /add_target <chat_id> <name>.")
        return
    await message.answer("Registered simulation targets:\n" + "\n".join(
        f"• {title} — {chat_id}" for chat_id, title, _ in rows
    ))


@dp.message(Command("simulate_poll"))
async def simulate_poll(message: Message):
    if not message.from_user or not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split()
    if len(parts) not in (3, 4):
        await message.answer("Usage: /simulate_poll 100 4 all  (or replace all with a registered chat ID)")
        return
    try:
        count, options = int(parts[1]), int(parts[2])
        if not 1 <= count <= 10000 or not 2 <= options <= 10:
            raise ValueError
    except ValueError:
        await message.answer("Use 1–10000 votes and 2–10 options.")
        return
    selector = parts[3] if len(parts) == 4 else "all"
    targets = get_targets(selector)
    if not targets:
        await message.answer("No matching target. Register chats first with /add_target, or use 'all'.")
        return
    campaign = "poll-" + uuid.uuid4().hex[:8]
    per_target = count
    for chat_id, title, _ in targets:
        distribution = [0] * options
        for i in range(per_target):
            choice = random.randrange(options)
            distribution[choice] += 1
            record(campaign, "poll_vote", f"virtual-user-{i+1:05d}", f"{title} ({chat_id})",
                   f"option={choice+1}")
        summary = ", ".join(f"Option {i+1}: {n}" for i, n in enumerate(distribution))
        log.info("Campaign %s target %s: %s", campaign, title, summary)
    await message.answer(
        f"SIMULATION ONLY — campaign {campaign}\nGenerated {per_target} virtual votes for each "
        f"of {len(targets)} registered target(s) ({per_target * len(targets)} total).\n"
        "No Telegram polls were voted on."
    )


@dp.message(Command("simulate_reactions"))
async def simulate_reactions(message: Message):
    if not message.from_user or not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 3:
        await message.answer("Usage: /simulate_reactions 75 👍 all  (or replace all with a registered chat ID)")
        return
    tail = parts[2].split(maxsplit=1)
    emoji = tail[0].strip()
    selector = tail[1].strip() if len(tail) == 2 else "all"
    try:
        count = int(parts[1])
        if not 1 <= count <= 10000 or not emoji or len(emoji) > 32:
            raise ValueError
    except ValueError:
        await message.answer("Use a count from 1–10000 and one emoji.")
        return
    targets = get_targets(selector)
    if not targets:
        await message.answer("No matching target. Register chats first with /add_target, or use 'all'.")
        return
    campaign = "react-" + uuid.uuid4().hex[:8]
    for chat_id, title, _ in targets:
        for i in range(count):
            record(campaign, "reaction", f"virtual-user-{i+1:05d}", f"{title} ({chat_id})", emoji)
    await message.answer(
        f"SIMULATION ONLY — campaign {campaign}\nGenerated {count} virtual {emoji} events for each "
        f"of {len(targets)} target(s) ({count * len(targets)} total).\n"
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
        rows = con.execute(
            "SELECT target,kind,COUNT(*) FROM events GROUP BY target,kind ORDER BY target,kind"
        ).fetchall()
        real_count = con.execute("SELECT COUNT(*) FROM real_reactions").fetchone()[0]
    if rows:
        lines, current = [], None
        for target, kind, count in rows:
            if target != current:
                current = target
                lines.append(f"\n{target}")
            lines.append(f"  • {kind}: {count}")
        simulated = "\n".join(lines).strip()
    else:
        simulated = "No simulation events yet."
    await message.answer(
        "Engagement Test Report\n\nSIMULATED DATA BY TARGET\n" + simulated +
        f"\n\nREAL REACTION UPDATES OBSERVED: {real_count}\n"
        "Observed updates are separate from simulation data."
    )


@dp.message_reaction()
async def observe_reaction(update: MessageReactionUpdated):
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
        raise RuntimeError("Set BOT_TOKEN in Render environment variables.")
    if not ADMIN_IDS:
        raise RuntimeError("Set at least one numeric Telegram user ID in ADMIN_IDS.")
    db().close()
    bot = Bot(TOKEN)
    await dp.start_polling(bot, allowed_updates=["message", "message_reaction"])


if __name__ == "__main__":
    asyncio.run(main())
