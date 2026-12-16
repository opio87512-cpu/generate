# Telegram Engagement Test Lab

A Python Telegram bot for controlled engagement testing. It creates virtual poll votes, virtual reaction events, and synthetic user identities in SQLite. It can also observe real reaction-change updates from one configured Telegram group when Telegram permissions allow.

## Important boundaries

- Simulated votes are test records only. They do not cast votes in Telegram polls.
- Simulated reactions are test records only. They do not add reactions to Telegram messages.
- Virtual identities are synthetic IDs, not Telegram accounts.
- The observer records reaction changes Telegram actually sends to the bot. It cannot identify people who merely opened or viewed a post.
- The bot does not automate user accounts, bypass Telegram restrictions, or manipulate public engagement.

## Requirements

- Python 3.10+
- A Telegram bot token from https://t.me/BotFather
- Your numeric Telegram user ID
- For live reaction observation: add the bot to your group as an administrator and grant the relevant permission. Telegram only sends updates it makes available to the bot.

## Setup

1. Clone this repository.
2. Create and activate a virtual environment.
3. Install dependencies with: pip install -r requirements.txt
4. Copy .env.example to .env and fill in BOT_TOKEN, ADMIN_IDS, and optionally GROUP_ID.
5. Run: python bot.py

## Admin commands

| Command | Purpose |
|---|---|
| /simulate_poll 100 4 | Generate 100 virtual votes across 4 options |
| /simulate_reactions 75 👍 | Generate 75 virtual reaction events |
| /users 50 | Create 50 synthetic test identities |
| /report | Summarize simulated events and observed real reaction updates |

Limits are bounded to keep test runs manageable.

## Data

SQLite database: engagement_tests.sqlite3 (configurable with DATABASE_PATH). Simulation events and observed real reaction updates are stored separately.

## Telegram limitations

The Bot API does not let a bot cast native poll votes as arbitrary users or add reactions on behalf of arbitrary users. Poll-answer updates are available for polls sent by the bot; visibility into other polls is limited. Message reaction updates require appropriate group setup and Telegram permissions. A bot cannot reliably know who viewed a post merely from a public link being opened.

## Next development steps

- Add a dashboard and CSV export for test campaigns.
- Add anomaly scoring for burst rate, concentration, and repeated synthetic actor patterns.
- Add automated tests for event generation and report aggregation.
