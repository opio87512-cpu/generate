import asyncio
import logging
import os
import random
import sqlite3
import uuid
from datetime import datetime, timezone

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.exceptions import TelegramAPIError
from aiogram.types import (
    CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup,
    Message, MessageReactionUpdated, ReactionTypeEmoji,
)
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()}
DB_PATH = os.getenv("DATABASE_PATH", "engagement_tests.sqlite3")
REACTION_EMOJI = os.getenv("REACTION_EMOJI", "👍").strip() or "👍"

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
    con.execute("""CREATE TABLE IF NOT EXISTS forwarded_posts (
        session_id TEXT PRIMARY KEY, admin_id INTEGER NOT NULL,
        source_chat_id INTEGER, source_message_id INTEGER,
        source_title TEXT NOT NULL, origin_type TEXT NOT NULL,
        preview TEXT NOT NULL, created_at TEXT NOT NULL
    )""")
    con.commit()
    return con


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def now():
    return datetime.now(timezone.utc).isoformat()


def record(campaign, kind, actor, target, detail):
    with db() as con:
        con.execute(
            "INSERT INTO events(campaign,kind,actor,target,detail,simulated,created_at) VALUES(?,?,?,?,?,?,?)",
            (campaign, kind, actor, target, detail, 1, now())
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


def post_keyboard(session_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="View session report", callback_data=f"post:{session_id}:report")]
    ])


def get_post(session_id, admin_id):
    with db() as con:
        return con.execute(
            "SELECT session_id,source_chat_id,source_message_id,source_title,origin_type,preview "
            "FROM forwarded_posts WHERE session_id=? AND admin_id=?",
            (session_id, admin_id)
        ).fetchone()


@dp.message(Command("start"))
async def start(message: Message):
    if not message.from_user or not is_admin(message.from_user.id):
        await message.answer("This is an administrator-only testing bot.")
        return
    await message.answer(
        "Telegram Engagement Management Bot\n\n"
        f"When you forward an eligible channel post, I try to add one real {REACTION_EMOJI} reaction from this bot account. "
        "This requires Telegram to expose the original channel and message, and the bot to have access and permission.\n\n"
        "Forward a channel post to me to try it. Virtual simulation commands remain separate and do not change Telegram engagement.\n\n"
        "/add_target <chat_id> <name> — register a reporting target\n"
        "/targets — list registered targets\n"
        "/simulate_poll <count> <options> [chat_id|all] — virtual poll votes\n"
        "/simulate_reactions <count> <emoji> [chat_id|all] — virtual reactions\n"
        "/users <count> — create virtual test identities\n"
        "/report — show totals by target\n/help — show commands"
    )


@dp.message(Command("help"))
async def help_cmd(message: Message):
    await start(message)


@dp.message(F.forward_origin)
async def forwarded_post(message: Message):
    if not message.from_user or not is_admin(message.from_user.id):
        return

    origin = message.forward_origin
    origin_type = type(origin).__name__
    source_chat_id = None
    source_message_id = getattr(origin, "message_id", None)
    source_title = "Forwarded post (source hidden or unavailable)"

    # Telegram exposes channel/chat metadata for some forwarded messages.
    source_chat = getattr(origin, "chat", None) or getattr(origin, "sender_chat", None)
    if source_chat is not None:
        source_chat_id = getattr(source_chat, "id", None)
        source_title = getattr(source_chat, "title", None) or getattr(source_chat, "username", None) or source_title
    else:
        sender_user = getattr(origin, "sender_user", None)
        if sender_user is not None:
            source_title = f"Forwarded post from user {sender_user.id}"
        hidden_name = getattr(origin, "sender_user_name", None)
        if hidden_name:
            source_title = f"Forwarded post from {hidden_name}"

    preview = (message.text or message.caption or "[Forwarded media/post without text]")[:500]
    session_id = uuid.uuid4().hex[:10]
    with db() as con:
        con.execute(
            "INSERT INTO forwarded_posts(session_id,admin_id,source_chat_id,source_message_id,source_title,origin_type,preview,created_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (session_id, message.from_user.id, source_chat_id, source_message_id,
             source_title, origin_type, preview, now())
        )

    source_line = f"Source: {source_title}"
    reaction_status = "No real reaction was attempted because Telegram did not provide the original channel post details."
    if origin_type == "MessageOriginChannel" and source_chat_id is not None and source_message_id is not None:
        try:
            await message.bot.set_message_reaction(
                chat_id=source_chat_id,
                message_id=source_message_id,
                reaction=[ReactionTypeEmoji(emoji=REACTION_EMOJI)],
            )
            reaction_status = f"✅ Added one real {REACTION_EMOJI} reaction from this bot to the original post."
        except TelegramAPIError as exc:
            log.warning("Could not react to forwarded source post %s/%s: %s", source_chat_id, source_message_id, exc)
            reaction_status = (
                f"⚠️ Could not add the {REACTION_EMOJI} reaction. Check that the bot is an administrator "
                "in the source channel and that this reaction is allowed."
            )
    if source_chat_id is not None:
        source_line += f" (chat ID: {source_chat_id})"
    if source_message_id is not None:
        source_line += f"\nOriginal message ID: {source_message_id}"
    if source_chat_id is None:
        source_line += "\nTelegram did not expose the original chat ID for this forward; this test will be linked to the forwarded copy."

    await message.answer(
        "📋 Forwarded post received — test session created.\n\n"
        f"{source_line}\n"
        f"Session: {session_id}\n\n"
        f"{reaction_status}\n\n"
        "Only one reaction from the bot account is attempted. Virtual vote/reaction commands, if used, remain private database simulations.",
        reply_markup=post_keyboard(session_id),
    )


@dp.callback_query(F.data.startswith("post:"))
async def forwarded_post_action(callback: CallbackQuery):
    if not callback.from_user or not is_admin(callback.from_user.id):
        await callback.answer("Not authorized.", show_alert=True)
        return
    parts = (callback.data or "").split(":")
    if len(parts) < 3:
        await callback.answer("Invalid test action.", show_alert=True)
        return
    session_id, action = parts[1], parts[2]
    post = get_post(session_id, callback.from_user.id)
    if not post:
        await callback.answer("Test session not found. Forward the post again.", show_alert=True)
        return

    _, source_chat_id, source_message_id, source_title, origin_type, preview = post
    target = f"{source_title} [post session {session_id}]"
    campaign = f"post-{session_id}"

    if action == "poll" and len(parts) == 5:
        count, options = int(parts[3]), int(parts[4])
        distribution = [0] * options
        for i in range(count):
            choice = random.randrange(options)
            distribution[choice] += 1
            record(campaign, "poll_vote", f"virtual-user-{i+1:05d}", target,
                   f"option={choice+1}; source_message_id={source_message_id}")
        summary = "\n".join(f"Option {i+1}: {n}" for i, n in enumerate(distribution))
        await callback.message.answer(
            f"SIMULATION ONLY — {count} virtual votes recorded for {source_title}.\n"
            f"Session: {session_id}\n{summary}\nNo Telegram poll was voted on."
        )
    elif action == "react" and len(parts) == 5:
        count, emoji = int(parts[3]), parts[4]
        for i in range(count):
            record(campaign, "reaction", f"virtual-user-{i+1:05d}", target,
                   f"{emoji}; source_message_id={source_message_id}")
        await callback.message.answer(
            f"SIMULATION ONLY — {count} virtual {emoji} reaction events recorded for {source_title}.\n"
            f"Session: {session_id}\nNo Telegram reactions were added."
        )
    elif action == "report":
        with db() as con:
            rows = con.execute(
                "SELECT kind,COUNT(*) FROM events WHERE campaign=? GROUP BY kind ORDER BY kind",
                (campaign,)
            ).fetchall()
        report_text = "\n".join(f"• {kind}: {count}" for kind, count in rows) or "No virtual activity recorded yet."
        await callback.message.answer(
            f"Post test report — {source_title}\nSession: {session_id}\n{report_text}\n\n"
            "All figures are virtual test records."
        )
    else:
        await callback.answer("Unknown test action.", show_alert=True)
        return
    await callback.answer("Virtual test saved.")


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
            (chat_id, title, "group_or_channel", now())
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
        await message.answer("Usage: /simulate_poll 100 4 all")
        return
    try:
        count, options = int(parts[1]), int(parts[2])
        if not 1 <= count <= 10000 or not 2 <= options <= 10:
            raise ValueError
    except ValueError:
        await message.answer("Use 1–10000 votes and 2–10 options.")
        return
    targets = get_targets(parts[3] if len(parts) == 4 else "all")
    if not targets:
        await message.answer("No matching target. Register chats first with /add_target, or use 'all'.")
        return
    campaign = "poll-" + uuid.uuid4().hex[:8]
    for chat_id, title, _ in targets:
        distribution = [0] * options
        for i in range(count):
            choice = random.randrange(options)
            distribution[choice] += 1
            record(campaign, "poll_vote", f"virtual-user-{i+1:05d}", f"{title} ({chat_id})",
                   f"option={choice+1}")
    await message.answer(
        f"SIMULATION ONLY — campaign {campaign}\nGenerated {count} virtual votes for each of "
        f"{len(targets)} target(s) ({count * len(targets)} total). No Telegram polls were voted on."
    )


@dp.message(Command("simulate_reactions"))
async def simulate_reactions(message: Message):
    if not message.from_user or not is_admin(message.from_user.id):
        return
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 3:
        await message.answer("Usage: /simulate_reactions 75 👍 all")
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
        f"of {len(targets)} target(s) ({count * len(targets)} total). No Telegram reactions were added."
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
            (update.chat.id, update.message_id, user_id, old_value, new_value, now())
        )


async def health_handler(reader, writer):
    try:
        request_line = await asyncio.wait_for(reader.readline(), timeout=5)
        while True:
            line = await asyncio.wait_for(reader.readline(), timeout=5)
            if line in (b"\r\n", b"\n", b""):
                break
        path = request_line.decode("utf-8", "ignore").split(" ")[1] if request_line else "/"
        if path in ("/", "/health", "/healthz"):
            body = b"Telegram Engagement Test Lab is running."
            status = b"200 OK"
        else:
            body = b"Not found"
            status = b"404 Not Found"
        writer.write(
            b"HTTP/1.1 " + status + b"\r\n"
            b"Content-Type: text/plain; charset=utf-8\r\n"
            b"Content-Length: " + str(len(body)).encode() + b"\r\n"
            b"Connection: close\r\n\r\n" + body
        )
        await writer.drain()
    except (asyncio.TimeoutError, ConnectionError, IndexError):
        pass
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except ConnectionError:
            pass


async def main():
    if not TOKEN:
        raise RuntimeError("Set BOT_TOKEN in Render environment variables.")
    if not ADMIN_IDS:
        raise RuntimeError("Set at least one numeric Telegram user ID in ADMIN_IDS.")
    con = db()
    con.close()

    # Render Web Services require an HTTP listener on the assigned PORT.
    port = int(os.getenv("PORT", "10000"))
    server = await asyncio.start_server(health_handler, "0.0.0.0", port)
    log.info("Health web server listening on 0.0.0.0:%s", port)

    bot = Bot(TOKEN)
    try:
        async with server:
            await asyncio.gather(
                server.serve_forever(),
                dp.start_polling(bot, allowed_updates=["message", "message_reaction", "message_reaction_count"]),
            )
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
