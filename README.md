# Advanced Telegram Music Bot — FadeHost

A group voice-chat music bot using:
- **python-telegram-bot** for BotFather bot commands
- **Pyrogram user assistant + PyTgCalls** for Telegram group voice chats
- **yt-dlp + FFmpeg** to prepare audio
- Per-group queues, now-playing, pause/resume, skip, stop, shuffle and queue controls

## Important: two Telegram identities are required

Telegram bot accounts cannot independently join group voice chats. This project uses:
1. `BOT_TOKEN`: the BotFather bot that receives commands.
2. `SESSION_STRING`: a separate Telegram **user account** used as the voice-chat assistant.

Add BOTH accounts to your group. The assistant user account must be allowed to join the group voice chat. Start a voice chat before using `/play`.

## FadeHost setup

1. Create a new Python app on FadeHost and upload this ZIP or push the files to a GitHub repository.
2. Use Python 3.10 or newer (Python 3.11 recommended).
3. Set the start command to `python main.py`.
4. Add these environment variables in the FadeHost app settings:

| Key | Value |
|---|---|
| `BOT_TOKEN` | Token from @BotFather |
| `API_ID` | Telegram API ID from https://my.telegram.org |
| `API_HASH` | Telegram API hash from https://my.telegram.org |
| `SESSION_STRING` | Pyrogram session string for the assistant user account |
| `DATA_DIR` | `/data` |

5. Deploy and check the live console. Do not put tokens or session strings in GitHub or inside `main.py`.

FadeHost provides FFmpeg in its app environment. The project stores audio cache files under `/data/cache`, which is persistent storage.

## Commands

| Command | Purpose | Permission |
|---|---|---|
| `/start` | Start message | Everyone |
| `/help` | Command list | Everyone |
| `/play song name` | Search and queue a track | Everyone |
| `/queue` | Show current and upcoming tracks | Everyone |
| `/nowplaying` or `/np` | Show current track | Everyone |
| `/pause` | Pause | Group admins |
| `/resume` | Resume | Group admins |
| `/skip` | Skip current track | Group admins |
| `/stop` | Stop and clear queue | Group admins |
| `/shuffle` | Shuffle upcoming queue | Group admins |
| `/clear` | Clear upcoming queue | Group admins |
| `/leave` | Assistant leaves group | Group admins |

## Notes / limitations

- This is a ready-to-deploy starter project, but the first deployment must be tested in your own Telegram group and FadeHost environment.
- The assistant account must already be a member of the group. If the voice chat is not active, start one from Telegram first.
- Search and supported media URLs are handled by `yt-dlp`; availability depends on the source website and its terms.
- Spotify links are not direct playable audio streams. This starter does not bypass Spotify DRM or subscription restrictions.
- Use only audio you own, have licensed, or are otherwise authorized to stream. Respect platform terms and copyright law.
- The in-memory queue resets if the process restarts. Downloaded cache files remain under `/data/cache`.
- FadeHost's free tier has limited memory/CPU; simultaneous streams and large downloads may need a higher plan.

## Local run

```bash
python -m pip install -r requirements.txt
# Set BOT_TOKEN, API_ID, API_HASH, SESSION_STRING and DATA_DIR in your environment.
python main.py
```

## Get a Pyrogram session string

Generate it on a trusted local computer using Pyrogram's session-string helper or a reputable, reviewed generator. Never send your session string to anyone. It gives access to the assistant Telegram account. If exposed, revoke the session from Telegram Settings > Devices.
