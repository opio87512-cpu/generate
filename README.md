# Telegram Engagement Test Lab

A Python Telegram bot for controlled, multi-chat engagement testing. All generated votes, reactions, and identities are virtual SQLite records. The bot does not cast native Telegram poll votes or add reactions to Telegram posts.

## Forward-to-Test workflow

1. Forward a Telegram post to the bot in a private chat.
2. The bot creates a private test session and displays an inline menu.
3. Choose a preset virtual poll test, virtual reaction test, or report.
4. Results are saved against that forwarded-post session and can be viewed separately.

The menu offers example presets (50/100 virtual poll votes; 25/75/150 virtual reaction events). These values are local test records only.

Telegram may hide the original source details for some forwards, especially protected or privacy-restricted content. When the original chat ID is unavailable, the bot labels the session using the forwarded copy and clearly reports that limitation. It does not attempt to bypass forwarding restrictions.

## Other commands

| Command | Purpose |
|---|---|
| `/start`, `/help` | Show instructions |
| `/add_target <chat_id> <name>` | Add a reporting target |
| `/targets` | List registered targets |
| `/simulate_poll <count> <options> [chat_id|all]` | Create virtual poll-vote records |
| `/simulate_reactions <count> <emoji> [chat_id|all]` | Create virtual reaction records |
| `/users <count>` | Create synthetic test identities |
| `/report` | Show virtual totals by target |

All administrative commands and forwarded-post menus are restricted to IDs in `ADMIN_IDS`.

## Render deployment

Create a **Web Service** connected to this repository.

- Build command: `pip install -r requirements.txt`
- Start command: `python bot.py`\n- Health check path: `/health`\n- The app listens on Render's assigned `PORT` and runs Telegram long polling alongside the HTTP health server.

Set environment variables:

| Key | Value |
|---|---|
| `BOT_TOKEN` | Your BotFather token |
| `ADMIN_IDS` | Your numeric Telegram user ID(s), comma-separated |
| `DATABASE_PATH` | `engagement_tests.sqlite3` |

Do not commit your real bot token. Configure persistent storage if you need SQLite data to survive redeployments or instance replacements.

## Data and limitations

- `forwarded_posts` stores the forwarded-post test session and source metadata when Telegram supplies it.
- `events` stores clearly labelled virtual simulation records.
- `real_reactions` stores actual reaction-change updates Telegram sends to the bot, separately from simulations.
- A forward does not always reveal the original chat or message. A bot cannot identify people who merely opened a post link.
- Synthetic identities are not Telegram accounts. No genuine votes or reactions are created or modified.
