import asyncio
import logging
import os
import re
import shutil
import tempfile
import traceback
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.exceptions import TelegramEntityTooLarge
from aiogram.filters import CommandStart
from aiogram.types import FSInputFile, Message
from dotenv import load_dotenv
from pyrogram import Client
from pyrogram.errors import MessageEmpty, MessageIdInvalid, PeerIdInvalid

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
API_ID = int(os.getenv("API_ID", "0"))
API_HASH = os.getenv("API_HASH", "").strip()
SESSION_STRING = os.getenv("SESSION_STRING", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)

if not BOT_TOKEN or not API_ID or not API_HASH or not SESSION_STRING:
    raise RuntimeError("BOT_TOKEN, API_ID, API_HASH hám SESSION_STRING environment variables kerek.")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("skachatqr")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
user_client = None

# Telegram Bot API hosted endpoint accepts files up to 50 MB.
# Keep a safety margin to avoid boundary/metadata-related rejections.
BOT_UPLOAD_LIMIT = 48 * 1024 * 1024


class FileTooLargeError(Exception):
    """The downloaded media cannot be sent within Telegram Bot API limits."""


LINK_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me)/(?:s/)?"
    r"(?:(?:c/)(\d+)|(\w+))/(\d+)",
    re.IGNORECASE,
)


def parse_post_link(text: str):
    match = LINK_RE.search(text or "")
    if not match:
        return None

    private_channel_id, username, message_id = match.groups()
    if private_channel_id:
        chat_id = int(f"-100{private_channel_id}")
    else:
        chat_id = username

    return chat_id, int(message_id)


async def probe_duration(video_path: Path) -> float:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return 0.0
    process = await asyncio.create_subprocess_exec(
        ffprobe, "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(video_path),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    stdout, _ = await process.communicate()
    if process.returncode != 0:
        return 0.0
    try:
        return float(stdout.decode().strip())
    except (TypeError, ValueError):
        return 0.0


async def compress_video(input_path: Path, output_path: Path, duration: float):
    """Re-encode an oversized video to fit safely under the Bot API upload cap."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise FileTooLargeError(
            "Video 48 MB-dan úlken, al serverde FFmpeg tabılmadı."
        )

    if not duration or duration <= 0:
        duration = await probe_duration(input_path)
    if not duration or duration <= 0:
        raise FileTooLargeError("Video uzınlıǵın anıqlaw múmkin bolmadı.")

    # Aim for ~42 MB, leaving room below Telegram's 50 MB limit.
    target_bytes = 42 * 1024 * 1024
    audio_bitrate = 96_000
    total_bitrate = int(target_bytes * 8 / duration * 0.90)
    video_bitrate = max(160_000, total_bitrate - audio_bitrate)

    command = [
        ffmpeg, "-y", "-i", str(input_path),
        "-map", "0:v:0", "-map", "0:a:0?",
        "-vf", "scale='min(1280,iw)':-2",
        "-c:v", "libx264", "-preset", "veryfast",
        "-b:v", str(video_bitrate),
        "-maxrate", str(video_bitrate),
        "-bufsize", str(video_bitrate * 2),
        "-c:a", "aac", "-b:a", str(audio_bitrate),
        "-movflags", "+faststart",
        str(output_path),
    ]

    process = await asyncio.create_subprocess_exec(
        *command,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await process.communicate()
    if process.returncode != 0 or not output_path.is_file():
        detail = stderr.decode("utf-8", errors="replace")[-1500:]
        raise RuntimeError(f"FFmpeg video compress qáteligi: {detail}")

    if output_path.stat().st_size > BOT_UPLOAD_LIMIT:
        raise FileTooLargeError(
            "Video qısqartılǵannan keyin de Telegram jiberiw sheginen úlken."
        )

    return output_path


@dp.message(CommandStart())
async def start_handler(message: Message):
    await message.answer(
        "Sálem! 👋\n"
        "Telegram jazbasınıń siltemesin jiberiń — media faylın alıp beremen."
    )


@dp.message(F.text)
async def link_handler(message: Message):
    parsed = parse_post_link(message.text)
    if not parsed:
        await message.answer(
            "Telegram jazbasınıń durıs siltemesin jiberiń.\n"
            "Mısalı: https://t.me/channel/123"
        )
        return

    chat_id, message_id = parsed
    status = await message.answer("⏳ Jazba tekserilip atır...")

    try:
        source_message = await user_client.get_messages(chat_id, message_id)
        if not source_message or not source_message.media:
            await status.edit_text("Bul siltemede júklewge bolatuǵın media tabılmadı.")
            return

        with tempfile.TemporaryDirectory(prefix="skachatqr_") as temp_dir:
            downloaded = await user_client.download_media(
                source_message,
                file_name=f"{temp_dir}/",
            )
            if not downloaded or not Path(downloaded).is_file():
                raise RuntimeError("Media faylı júklenbedi.")

            media_path = Path(downloaded)
            if media_path.stat().st_size > BOT_UPLOAD_LIMIT:
                video = source_message.video
                is_video = video is not None or (
                    source_message.document is not None
                    and (source_message.document.mime_type or "").startswith("video/")
                )
                if not is_video:
                    raise FileTooLargeError(
                        "Bul fayl 48 MB-dan úlken. Telegram bot arqalı jiberiw shegi — 50 MB."
                    )

                duration = float(video.duration or 0) if video else 0
                compressed_path = Path(temp_dir) / f"compressed_{media_path.stem}.mp4"
                await status.edit_text(
                    "🎞 Video ólshemi úlken. Sapasın múmkin bolǵanınsha saqlap, qısqartıp atırman..."
                )
                media_path = await compress_video(media_path, compressed_path, duration)

            upload = FSInputFile(media_path, filename=media_path.name)
            if source_message.video or (
                source_message.document is not None
                and (source_message.document.mime_type or "").startswith("video/")
            ):
                await message.answer_video(upload, caption="✅ Tayın!")
            elif source_message.photo:
                await message.answer_photo(upload, caption="✅ Tayın!")
            elif source_message.audio:
                await message.answer_audio(upload, caption="✅ Tayın!")
            elif source_message.animation:
                await message.answer_animation(upload, caption="✅ Tayın!")
            elif source_message.voice:
                await message.answer_voice(upload, caption="✅ Tayın!")
            else:
                await message.answer_document(upload, caption="✅ Tayın!")

        await status.delete()

    except FileTooLargeError as exc:
        await status.edit_text(
            f"⚠️ {exc}\nKishiirek fayldı jiberip kóriń."
        )
    except (MessageEmpty, MessageIdInvalid):
        await status.edit_text("Bul jazba tabılmadı yamasa óshirip taslanǵan.")
    except PeerIdInvalid:
        await status.edit_text("Bul kanalǵa kiriw múmkin emes. Akkaunt kanalǵa qosılǵanın tekseriń.")
    except TelegramEntityTooLarge:
        await status.edit_text(
            "⚠️ Fayl Telegram jiberiw sheginen úlken. Video bolsa, FFmpeg arqalı qısqartıp qayta urınıń."
        )
    except Exception:
        error = traceback.format_exc()
        logger.error("Media júklewde qátelik:\n%s", error)
        await status.edit_text("Házir bul xızmet waqıtsha islemey tur. Keyinirek qayta urınıp kóriń.")
        if ADMIN_ID:
            try:
                await bot.send_message(
                    ADMIN_ID,
                    "⚠️ SkachatQr xızmetinde qátelik júz berdi:\n" + error[-3500:],
                )
            except Exception:
                logger.exception("Adminǵa qátelik xabarın jiberiw múmkin bolmadı.")


async def main():
    global user_client

    user_client = Client(
        "skachatqr_user",
        api_id=API_ID,
        api_hash=API_HASH,
        session_string=SESSION_STRING,
        in_memory=True,
    )

    try:
        await user_client.start()
        logger.info("Telegram user client is ready.")
        await dp.start_polling(bot)
    finally:
        if user_client.is_connected:
            await user_client.stop()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
