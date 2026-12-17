import asyncio
import logging
import os
import re
import tempfile
import traceback
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.filters import CommandStart
from aiogram.enums import ChatAction
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.types.input_file import InputFile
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

local_api = TelegramAPIServer.from_base("http://127.0.0.1:8081", is_local=True)
bot = Bot(token=BOT_TOKEN, session=AiohttpSession(api=local_api))
dp = Dispatcher()
user_client = None
active_downloads: dict[int, asyncio.Task] = {}


def cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_download")
        ]]
    )


# Telegram Local Bot API server upload ceiling (2,000 MB).
BOT_UPLOAD_LIMIT = 2_000_000_000


class FileTooLargeError(Exception):
    """The file exceeds the Local Bot API upload size."""


def progress_bar(percent: float, width: int = 12) -> str:
    filled = min(width, max(0, int(percent * width / 100)))
    return "▰" * filled + "▱" * (width - filled)


async def update_progress(status: Message, phase: str, current: int, total: int):
    if not total:
        return
    percent = min(100, current * 100 / total)
    text = (
        f"{phase} ⏬\n"
        f"{progress_bar(percent)} {percent:.0f}%"
    )
    try:
        await status.edit_text(text, reply_markup=cancel_keyboard())
    except Exception as exc:
        # Telegram may reject an unchanged message; progress must continue regardless.
        if "message is not modified" not in str(exc).lower():
            logger.debug("Progress update skipped: %s", exc)


class ProgressInputFile(InputFile):
    """Stream a local file to the Bot API while reporting real upload progress."""

    def __init__(self, path: Path, callback, filename: str):
        super().__init__(filename=filename, chunk_size=64 * 1024)
        self.path = path
        self.callback = callback

    async def read(self, bot):
        total = self.path.stat().st_size
        sent = 0
        with self.path.open("rb") as file:
            while True:
                chunk = file.read(self.chunk_size)
                if not chunk:
                    break
                sent += len(chunk)
                await self.callback(sent, total)
                yield chunk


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


@dp.message(CommandStart())
async def start_handler(message: Message):
    if message.from_user and message.from_user.id in active_downloads:
        await message.answer("⏳ Aldıńǵı video júklenip atır. Ol tamam bolǵanınsha kútiń.")
        return
    await message.answer(
        "Sálem! 👋\n"
        "Telegram jazbasınıń siltemesin jiberiń — media faylın alıp beremen."
    )


@dp.message(F.text)
async def link_handler(message: Message):
    user_id = message.from_user.id
    running_task = active_downloads.get(user_id)
    if running_task and not running_task.done():
        await message.answer("⏳ Aldıńǵı video ele júklenip atır. Tamam bolǵanınsha kútiń, keyin jańa silteme jiberiń.")
        return

    parsed = parse_post_link(message.text)
    if not parsed:
        await message.answer(
            "Telegram jazbasınıń durıs siltemesin jiberiń.\n"
            "Mısalı: https://t.me/channel/123"
        )
        return

    chat_id, message_id = parsed
    current_task = asyncio.current_task()
    active_downloads[user_id] = current_task
    status = await message.answer(
        "⏳ Jazba tekserilip atır...",
        reply_markup=cancel_keyboard(),
    )

    try:
        source_message = await user_client.get_messages(chat_id, message_id)
        if not source_message or not source_message.media:
            await status.edit_text("Bul siltemede júklewge bolatuǵın media tabılmadı.", reply_markup=None)
            return

        with tempfile.TemporaryDirectory(prefix="skachatqr_") as temp_dir:
            await update_progress(status, "📥 Fayl júklenip atır", 0, 100)
            last_download_update = 0

            async def download_progress(current, total, *_):
                nonlocal last_download_update
                percent = int(current * 100 / total) if total else 0
                if percent >= last_download_update + 2 or current >= total:
                    last_download_update = percent
                    await update_progress(status, "📥 Fayl júklenip atır", current, total)

            downloaded = await user_client.download_media(
                source_message,
                file_name=f"{temp_dir}/",
                progress=download_progress,
            )
            if not downloaded or not Path(downloaded).is_file():
                raise RuntimeError("Media faylı júklenbedi.")

            media_path = Path(downloaded)
            file_size = media_path.stat().st_size
            # Telegram's native video media is MP4-compatible. Video documents may
            # be MKV, MOV, WEBM, etc.; keep those as documents to preserve the
            # original filename, extension, and container format.
            is_native_video = source_message.video is not None
            video_width = source_message.video.width if is_native_video else None
            video_height = source_message.video.height if is_native_video else None
            video_duration = source_message.video.duration if is_native_video else None
            is_video = is_native_video or (
                source_message.document is not None
                and (source_message.document.mime_type or "").startswith("video/")
            )

            if file_size > BOT_UPLOAD_LIMIT:
                raise FileTooLargeError(
                    "Fayl 2,000 MB sheginen úlken. Telegram Local Bot API bul ólshemnen úlken fayldı qabıl etpeydi."
                )

            last_upload_update = 0

            async def bot_upload_progress(current, total):
                nonlocal last_upload_update
                percent = int(current * 100 / total) if total else 0
                if percent >= last_upload_update + 2 or current >= total:
                    last_upload_update = percent
                    await update_progress(status, "📤 Fayl jiberilip atır", current, total)

            upload = ProgressInputFile(media_path, bot_upload_progress, media_path.name)
            action = ChatAction.UPLOAD_VIDEO if is_video else ChatAction.UPLOAD_DOCUMENT
            action_task = asyncio.create_task(keep_chat_action(message.chat.id, action))
            try:
                if source_message.video:
                    await message.answer_video(
                        upload,
                        caption="✅ Tayın!",
                        duration=video_duration,
                        width=video_width,
                        height=video_height,
                        supports_streaming=True,
                    )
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
            finally:
                action_task.cancel()
                await asyncio.gather(action_task, return_exceptions=True)

        await status.delete()

    except asyncio.CancelledError:
        try:
            await status.edit_text("❌ Júklew biykar etildi.", reply_markup=None)
        except Exception:
            logger.debug("Could not update cancelled download status.", exc_info=True)
    except FileTooLargeError as exc:
        await status.edit_text(f"⚠️ {exc}", reply_markup=None)
    except (MessageEmpty, MessageIdInvalid):
        await status.edit_text("Bul jazba tabılmadı yamasa óshirip taslanǵan.", reply_markup=None)
    except PeerIdInvalid:
        await status.edit_text(
            "Bul Telegram kanalǵa kiriw múmkin emes. Siltemeni tekseriń yamasa kanalǵa kiriw huqıqı bar akkaunt penen qayta urınıń.",
            reply_markup=None,
        )
    except Exception:
        error = traceback.format_exc()
        logger.error("Media júklewde qátelik:\n%s", error)
        await status.edit_text(
            "Házir bul xızmet waqıtsha islemey tur. Keyinirek qayta urınıp kóriń.",
            reply_markup=None,
        )
        if ADMIN_ID:
            try:
                await bot.send_message(
                    ADMIN_ID,
                    "⚠️ SkachatQr xızmetinde qátelik júz berdi:\n" + error[-3500:],
                )
            except Exception:
                logger.exception("Adminǵa qátelik xabarın jiberiw múmkin bolmadı.")
    finally:
        if active_downloads.get(user_id) is current_task:
            active_downloads.pop(user_id, None)


async def keep_chat_action(chat_id: int, action: ChatAction):
    try:
        while True:
            await bot.send_chat_action(chat_id=chat_id, action=action)
            await asyncio.sleep(4)
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.debug("Chat action update stopped.", exc_info=True)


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
