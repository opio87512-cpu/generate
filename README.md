# Telegram Engagement Management Bot

A Python Telegram bot that can add one real reaction from the bot account to an eligible original channel post when an administrator forwards that post to the bot. Virtual vote/reaction simulations remain separate SQLite test records and never change real Telegram engagement.

## Forward-and-react workflow

1. Add the bot as an administrator to the source channel and grant the permissions Telegram requires for reacting.
2. Forward a channel post to the bot in a private chat.
3. If Telegram includes the original channel and message identifiers, the bot calls Telegram's `setMessageReaction` method and attempts to add one configured reaction from the bot account to the original post.
4. The bot reports whether the reaction was added or why it could not be attempted.
5. A session report remains available from the forwarded-message menu.

The Bot API currently permits a non-Premium bot to set up to one reaction per message. Paid reactions are not supported. The reaction is from the bot itself, not from other users. Group forwards and privacy-restricted forwards may not expose enough source metadata to target the original post.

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

Set `REACTION_EMOJI` to choose the bot's reaction (default: `👍`). Use an emoji that is allowed in the source channel. The bot must have access to the original channel; adding it as an administrator is recommended for channel management and reaction-update visibility.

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
| `REACTION_EMOJI` | `👍` (optional; one reaction used on eligible forwarded channel posts) |

Do not commit your real bot token. Configure persistent storage if you need SQLite data to survive redeployments or instance replacements.

## Data and limitations

- `forwarded_posts` stores the forwarded-post test session and source metadata when Telegram supplies it.
- `events` stores clearly labelled virtual simulation records.
- `real_reactions` stores actual user reaction-change updates Telegram sends to the bot, separately from simulations. Telegram does not send `message_reaction` updates for reactions set by bots.
- A forward does not always reveal the original chat or message. A bot cannot identify people who merely opened a post link.
- Synthetic identities are not Telegram accounts. Virtual poll votes and virtual reaction events do not change Telegram. The bot's configured single reaction on an eligible original channel post is a real reaction made by the bot account.
