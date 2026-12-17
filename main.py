import asyncio
import logging
import os
import re
import tempfile
import traceback
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.enums import ChatAction
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from dotenv import load_dotenv
from pyrogram import Client
from pyrogram.errors import MessageEmpty, MessageIdInvalid, PeerIdInvalid

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
API_ID = int(os.getenv("API_ID", "0"))
API_HASH = os.getenv("API_HASH", "").strip()
SESSION_STRING = os.getenv("SESSION_STRING", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
ARCHIVE_CHANNEL_ID = os.getenv("ARCHIVE_CHANNEL_ID", "").strip()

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
active_downloads: dict[int, asyncio.Task] = {}


def cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_download")
        ]]
    )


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

    if not ARCHIVE_CHANNEL_ID:
        await message.answer("⚠️ Arxiv kanal sozlanbaǵan. Admin ARCHIVE_CHANNEL_ID parametrin kirgiziwi kerek.")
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
            # Upload to the private archive channel with the user account.
            archive_chat = int(ARCHIVE_CHANNEL_ID) if ARCHIVE_CHANNEL_ID.lstrip("-").isdigit() else ARCHIVE_CHANNEL_ID
            last_archive_update = 0

            async def archive_progress(current, total, *_):
                nonlocal last_archive_update
                percent = int(current * 100 / total) if total else 0
                if percent >= last_archive_update + 2 or current >= total:
                    last_archive_update = percent
                    await update_progress(status, "📦 Arxiv kanalǵa júklenip atır", current, total)

            caption = f"SkachatQr | Buyırtpa ID: {message.chat.id}_{message.message_id}"
            if source_message.video:
                archived = await user_client.send_video(archive_chat, str(media_path), caption=caption, width=video_width, height=video_height, duration=video_duration, supports_streaming=True, progress=archive_progress)
            elif source_message.photo:
                archived = await user_client.send_photo(archive_chat, str(media_path), caption=caption, progress=archive_progress)
            elif source_message.audio:
                archived = await user_client.send_audio(archive_chat, str(media_path), caption=caption, progress=archive_progress)
            elif source_message.animation:
                archived = await user_client.send_animation(archive_chat, str(media_path), caption=caption, progress=archive_progress)
            elif source_message.voice:
                archived = await user_client.send_voice(archive_chat, str(media_path), caption=caption, progress=archive_progress)
            else:
                archived = await user_client.send_document(archive_chat, str(media_path), caption=caption, progress=archive_progress)

            await status.edit_text("📤 Arxivdan sizge jiberilip atır...", reply_markup=cancel_keyboard())
            await bot.copy_message(chat_id=message.chat.id, from_chat_id=archive_chat, message_id=archived.id)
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
