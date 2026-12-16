# Telegram Engagement Test Lab

A Python Telegram bot for controlled, multi-chat engagement testing. It creates virtual poll votes, virtual reaction events, and synthetic user identities in SQLite. It can also observe actual reaction-change updates from chats where Telegram delivers them to the bot.

## Important boundaries

- Simulated votes are local test records only. They do not cast votes in Telegram polls.
- Simulated reactions are local test records only. They do not add reactions to Telegram messages.
- Virtual identities are synthetic IDs, not Telegram accounts.
- The observer stores actual reaction-change updates Telegram sends to the bot. It cannot identify people who merely opened or viewed a post.
- The bot does not automate user accounts, bypass Telegram restrictions, or manipulate public engagement.

## Requirements

- Python 3.10+
- A Telegram bot token from https://t.me/BotFather
- Your numeric Telegram user ID
- To observe reaction changes, add the bot to the relevant chats and configure the permissions/update access Telegram supports.

## Render deployment

Create a **Background Worker** connected to this repository.

- Build command: `pip install -r requirements.txt`
- Start command: `python bot.py`

Set these environment variables in Render:

| Key | Value |
|---|---|
| `BOT_TOKEN` | Your BotFather token |
| `ADMIN_IDS` | Your numeric Telegram user ID(s), comma-separated |
| `DATABASE_PATH` | `engagement_tests.sqlite3` |

Do not commit your real bot token to GitHub. For persistent records across redeployments, configure persistent storage or move the database to a managed database.

## Registering multiple test targets

Register each group or channel using its numeric chat ID and a descriptive name:

```
/add_target -1001234567890 My Group
/add_target -1009876543210 News Channel
/targets
```

These are simulation labels only. Registering a target does not send messages or modify its polls/reactions.

## Admin commands

| Command | Purpose |
|---|---|
| `/add_target <chat_id> <name>` | Register a group/channel as a local simulation target |
| `/targets` | List registered targets |
| `/simulate_poll 100 4 all` | Generate 100 virtual votes per registered target, across 4 options |
| `/simulate_poll 100 4 -1001234567890` | Generate virtual votes for one registered target |
| `/simulate_reactions 75 👍 all` | Generate 75 virtual reaction events per registered target |
| `/simulate_reactions 75 👍 -1001234567890` | Generate virtual reaction events for one target |
| `/users 50` | Create 50 synthetic test identities |
| `/report` | Show simulation totals separately by target |

The count limit is 10,000 per target per command. The `all` selector applies the requested count to every registered target.

## Data

SQLite database: `engagement_tests.sqlite3` (configurable with `DATABASE_PATH`). Simulation events, registered targets, and observed real reaction updates are stored separately.

## Telegram limitations

The Bot API does not let a bot cast native poll votes as arbitrary users or add reactions on behalf of arbitrary users. Poll-answer updates are available for polls sent by the bot; visibility into other polls is limited. Message reaction updates depend on Telegram's supported update types and chat permissions. A bot cannot reliably know who viewed a post merely because a public link was opened.
