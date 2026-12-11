import asyncio
import logging
import os
import random
import re
import shutil
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from pyrogram import Client
from pytgcalls import PyTgCalls, filters as call_filters
from pytgcalls.types import MediaStream, StreamEnded
from telegram import Update
from telegram.constants import ChatType
from telegram.ext import (
    Application, CommandHandler, ContextTypes, MessageHandler, filters
)

# --------------------------- Configuration ---------------------------
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
API_ID = os.getenv("API_ID", "").strip()
API_HASH = os.getenv("API_HASH", "").strip()
SESSION_STRING = os.getenv("SESSION_STRING", "").strip()
DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
CACHE_DIR = DATA_DIR / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

if not all((BOT_TOKEN, API_ID, API_HASH, SESSION_STRING)):
    raise RuntimeError(
        "Missing environment variables. Set BOT_TOKEN, API_ID, API_HASH "
        "and SESSION_STRING in FadeHost."
    )

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s"
)
log = logging.getLogger("advanced-music-bot")

assistant = Client(
    "music_assistant",
    api_id=int(API_ID),
    api_hash=API_HASH,
    session_string=SESSION_STRING,
)
calls = PyTgCalls(assistant)

@dataclass
class Track:
    title: str
    path: str
    webpage_url: str
    duration: Optional[int]
    requester: str

queues = defaultdict(deque)
current_tracks = {}
locks = defaultdict(asyncio.Lock)

def duration_text(seconds):
    if not seconds:
        return "LIVE / Unknown"
    minutes, sec = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{sec:02d}" if hours else f"{minutes}:{sec:02d}"

def safe_title(value):
    return re.sub(r"[<>]", "", str(value or "Unknown"))[:180]

async def download_track(query: str, requester: str) -> Track:
    """Resolve a search phrase or supported media URL with yt-dlp."""
    import yt_dlp

    ydl_opts = {
        "format": "bestaudio/best",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "outtmpl": str(CACHE_DIR / "%(id)s.%(ext)s"),
        "postprocessors": [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }],
        "restrictfilenames": True,
    }

    def _extract():
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            target = query if re.match(r"^https?://", query, re.I) else f"ytsearch1:{query}"
            info = ydl.extract_info(target, download=True)
            if "entries" in info:
                info = next((entry for entry in info["entries"] if entry), None)
            if not info:
                raise ValueError("No playable result found.")
            # yt-dlp's postprocessor changes the extension to mp3.
            filename = ydl.prepare_filename(info)
            mp3_path = str(Path(filename).with_suffix(".mp3"))
            if not Path(mp3_path).exists():
                # Some extractors already return the final filepath.
                mp3_path = info.get("_filename") or filename
            if not Path(mp3_path).exists():
                matches = sorted(CACHE_DIR.glob(f"{info.get('id', '')}*.mp3"))
                if matches:
                    mp3_path = str(matches[-1])
            if not Path(mp3_path).exists():
                raise FileNotFoundError("Downloaded audio file was not found.")
            return Track(
                title=safe_title(info.get("title")),
                path=mp3_path,
                webpage_url=info.get("webpage_url") or query,
                duration=info.get("duration"),
                requester=requester,
            )

    return await asyncio.to_thread(_extract)

async def start_next(chat_id: int, bot=None):
    async with locks[chat_id]:
        while queues[chat_id]:
            track = queues[chat_id].popleft()
            try:
                await calls.play(chat_id, MediaStream(track.path))
                current_tracks[chat_id] = track
                if bot:
                    await bot.send_message(
                        chat_id,
                        f"🎶 <b>Now playing</b>\\n"
                        f"<a href=\\\"{track.webpage_url}\\\">{track.title}</a>\\n"
                        f"⏱ {duration_text(track.duration)}  •  "
                        f"Added by {track.requester}",
                        parse_mode="HTML",
                        disable_web_page_preview=True,
                    )
                return True
            except Exception:
                log.exception("Could not start track in %s", chat_id)
                current_tracks.pop(chat_id, None)
                try:
                    if bot:
                        await bot.send_message(
                            chat_id,
                            "❌ Couldn't start that track. Trying the next one…"
                        )
                except Exception:
                    pass
        current_tracks.pop(chat_id, None)
        return False

@calls.on_update(call_filters.stream_end())
async def on_stream_end(_: PyTgCalls, update: StreamEnded):
    chat_id = update.chat_id
    current_tracks.pop(chat_id, None)
    await start_next(chat_id)

def group_only(update: Update):
    return bool(update.effective_chat and update.effective_chat.type in
                (ChatType.GROUP, ChatType.SUPERGROUP))

async def is_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_chat or not update.effective_user:
        return False
    try:
        member = await context.bot.get_chat_member(
            update.effective_chat.id, update.effective_user.id
        )
        return member.status in ("administrator", "creator")
    except Exception:
        return False

async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "🎧 <b>Advanced Music Bot is online!</b>\n\n"
        "Add me and the assistant account to a group, start a voice chat, "
        "then use /play song name.\n\nUse /help for commands.",
        parse_mode="HTML",
    )

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "<b>🎵 MUSIC COMMANDS</b>\n"
        "/play <code>song name or URL</code> — play / add to queue\n"
        "/pause — pause playback (admins)\n"
        "/resume — resume playback (admins)\n"
        "/skip — skip current track (admins)\n"
        "/stop — stop and clear queue (admins)\n"
        "/queue — show upcoming tracks\n"
        "/nowplaying — current track\n"
        "/shuffle — shuffle queue (admins)\n"
        "/clear — clear upcoming queue (admins)\n"
        "/leave — assistant leaves voice chat (admins)\n"
        "/help — show this help\n\n"
        "⚠️ The assistant user account must be a group member. "
        "Start a Telegram voice chat before playback.",
        parse_mode="HTML",
    )

async def play_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not group_only(update):
        await update.effective_message.reply_text("Use /play in a group.")
        return
    query = " ".join(context.args).strip()
    if not query:
        await update.effective_message.reply_text(
            "Usage: /play <song name or supported URL>"
        )
        return

    msg = await update.effective_message.reply_text("🔎 Finding and preparing audio…")
    try:
        track = await download_track(query, update.effective_user.mention_html())
        chat_id = update.effective_chat.id
        if chat_id in current_tracks:
            queues[chat_id].append(track)
            position = len(queues[chat_id])
            await msg.edit_text(
                f"➕ <b>Added to queue</b>\n{track.title}\n"
                f"📍 Position: {position}",
                parse_mode="HTML",
            )
        else:
            # If no active local track, ask PyTgCalls to begin playback.
            queues[chat_id].appendleft(track)
            ok = await start_next(chat_id, context.bot)
            if ok:
                await msg.delete()
            else:
                await msg.edit_text(
                    "❌ Couldn't start playback. Ensure a voice chat is active "
                    "and the assistant account is in this group."
                )
    except Exception as exc:
        log.exception("Play command failed")
        await msg.edit_text(f"❌ Error: {safe_title(exc)}")

async def pause_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not group_only(update):
        return
    if not await is_admin(update, context):
        await update.effective_message.reply_text("Only group admins can pause.")
        return
    try:
        await calls.pause(update.effective_chat.id)
        await update.effective_message.reply_text("⏸ Paused.")
    except Exception as exc:
        await update.effective_message.reply_text(f"Couldn't pause: {safe_title(exc)}")

async def resume_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not group_only(update):
        return
    if not await is_admin(update, context):
        await update.effective_message.reply_text("Only group admins can resume.")
        return
    try:
        await calls.resume(update.effective_chat.id)
        await update.effective_message.reply_text("▶️ Resumed.")
    except Exception as exc:
        await update.effective_message.reply_text(f"Couldn't resume: {safe_title(exc)}")

async def skip_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not group_only(update):
        return
    if not await is_admin(update, context):
        await update.effective_message.reply_text("Only group admins can skip.")
        return
    chat_id = update.effective_chat.id
    try:
        await calls.leave_call(chat_id)
    except Exception:
        pass
    current_tracks.pop(chat_id, None)
    if await start_next(chat_id, context.bot):
        await update.effective_message.reply_text("⏭ Skipped.")
    else:
        await update.effective_message.reply_text("⏹ Queue finished.")

async def stop_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not group_only(update):
        return
    if not await is_admin(update, context):
        await update.effective_message.reply_text("Only group admins can stop.")
        return
    chat_id = update.effective_chat.id
    queues[chat_id].clear()
    current_tracks.pop(chat_id, None)
    try:
        await calls.leave_call(chat_id)
    except Exception:
        pass
    await update.effective_message.reply_text("⏹ Playback stopped and queue cleared.")

async def queue_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not group_only(update):
        return
    chat_id = update.effective_chat.id
    upcoming = list(queues[chat_id])
    lines = []
    current = current_tracks.get(chat_id)
    if current:
        lines.append(f"🎧 <b>Now:</b> {current.title}")
    if upcoming:
        lines.append("<b>Up next:</b>")
        lines.extend(f"{i}. {track.title}" for i, track in enumerate(upcoming[:15], 1))
    if not lines:
        lines = ["The queue is empty."]
    if len(upcoming) > 15:
        lines.append(f"…and {len(upcoming) - 15} more.")
    await update.effective_message.reply_text("\n".join(lines), parse_mode="HTML")

async def nowplaying_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    track = current_tracks.get(update.effective_chat.id)
    if not track:
        await update.effective_message.reply_text("Nothing is playing right now.")
        return
    await update.effective_message.reply_text(
        f"🎶 <b>Now playing</b>\n<a href=\"{track.webpage_url}\">{track.title}</a>\n"
        f"⏱ {duration_text(track.duration)}",
        parse_mode="HTML", disable_web_page_preview=True,
    )

async def shuffle_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not group_only(update):
        return
    if not await is_admin(update, context):
        await update.effective_message.reply_text("Only group admins can shuffle.")
        return
    items = list(queues[update.effective_chat.id])
    random.shuffle(items)
    queues[update.effective_chat.id] = deque(items)
    await update.effective_message.reply_text("🔀 Queue shuffled.")

async def clear_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not group_only(update):
        return
    if not await is_admin(update, context):
        await update.effective_message.reply_text("Only group admins can clear the queue.")
        return
    queues[update.effective_chat.id].clear()
    await update.effective_message.reply_text("🗑 Upcoming queue cleared.")

async def leave_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not group_only(update):
        return
    if not await is_admin(update, context):
        await update.effective_message.reply_text("Only group admins can make the assistant leave.")
        return
    chat_id = update.effective_chat.id
    queues[chat_id].clear()
    current_tracks.pop(chat_id, None)
    try:
        await calls.leave_call(chat_id)
    except Exception:
        pass
    try:
        await assistant.leave_chat(chat_id)
    except Exception:
        pass
    await update.effective_message.reply_text("👋 Assistant left the group voice chat.")

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    log.error("Unhandled Telegram error: %s", context.error, exc_info=context.error)

async def post_init(application: Application):
    log.info("Starting assistant user client…")
    await assistant.start()
    log.info("Starting PyTgCalls…")
    await calls.start()
    me = await assistant.get_me()
    log.info("Assistant logged in as @%s", me.username or me.id)

async def post_shutdown(application: Application):
    try:
        await calls.stop()
    except Exception:
        pass
    try:
        await assistant.stop()
    except Exception:
        pass

def main():
    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("play", play_cmd))
    app.add_handler(CommandHandler("pause", pause_cmd))
    app.add_handler(CommandHandler("resume", resume_cmd))
    app.add_handler(CommandHandler("skip", skip_cmd))
    app.add_handler(CommandHandler("stop", stop_cmd))
    app.add_handler(CommandHandler("queue", queue_cmd))
    app.add_handler(CommandHandler("nowplaying", nowplaying_cmd))
    app.add_handler(CommandHandler("np", nowplaying_cmd))
    app.add_handler(CommandHandler("shuffle", shuffle_cmd))
    app.add_handler(CommandHandler("clear", clear_cmd))
    app.add_handler(CommandHandler("leave", leave_cmd))
    app.add_error_handler(error_handler)
    log.info("Bot polling started.")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
