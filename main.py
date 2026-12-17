import asyncio
import logging
import os
import re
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

# Hosted Telegram Bot API upload cap; larger files use the linked MTProto account.
BOT_UPLOAD_LIMIT = 48 * 1024 * 1024
# Conservative MTProto upload ceiling for regular Telegram accounts.
MTPROTO_UPLOAD_LIMIT = 2 * 1024 * 1024 * 1024


class FileTooLargeError(Exception):
    """The file exceeds the supported upload size."""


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


async def send_large_file_via_user_account(
    recipient_id: int,
    recipient_username: str | None,
    file_path: Path,
    is_video: bool,
):
    """Send files above the hosted Bot API limit through the linked MTProto account."""
    recipient = f"@{recipient_username}" if recipient_username else recipient_id

    if is_video:
        return await user_client.send_video(
            chat_id=recipient,
            video=str(file_path),
            caption="✅ Tayın!",
            supports_streaming=True,
        )

    return await user_client.send_document(
        chat_id=recipient,
        document=str(file_path),
        caption="✅ Tayın!",
    )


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
            file_size = media_path.stat().st_size
            is_video = source_message.video is not None or (
                source_message.document is not None
                and (source_message.document.mime_type or "").startswith("video/")
            )

            if file_size > MTPROTO_UPLOAD_LIMIT:
                raise FileTooLargeError(
                    "Fayl 2 GB-dan úlken. Telegram akkauntınıń júklew sheginen asıp ketti."
                )

            if file_size > BOT_UPLOAD_LIMIT:
                await status.edit_text(
                    "📤 Fayl 50 MB-dan úlken. Original sapasın saqlap, Telegram akkauntı arqalı jiberip atırman..."
                )
                await send_large_file_via_user_account(
                    recipient_id=message.from_user.id,
                    recipient_username=message.from_user.username,
                    file_path=media_path,
                    is_video=is_video,
                )
                await status.edit_text(
                    "✅ Fayl jiberildi! Ol sizge baylanǵan Telegram akkauntı arqalı jetkizildi."
                )
                return

            upload = FSInputFile(media_path, filename=media_path.name)
            try:
                if source_message.video:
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
            except TelegramEntityTooLarge:
                # Rare boundary case: retry through MTProto while the temp file still exists.
                await status.edit_text(
                    "📤 Telegram Bot API fayldı qabıl etpedi. Original fayldı basqa kanal arqalı jiberip atırman..."
                )
                await send_large_file_via_user_account(
                    recipient_id=message.from_user.id,
                    recipient_username=message.from_user.username,
                    file_path=media_path,
                    is_video=is_video,
                )
                await status.edit_text(
                    "✅ Fayl jiberildi! Ol sizge baylanǵan Telegram akkauntı arqalı jetkizildi."
                )
                return

        await status.delete()

    except FileTooLargeError as exc:
        await status.edit_text(f"⚠️ {exc}")
    except (MessageEmpty, MessageIdInvalid):
        await status.edit_text("Bul jazba tabılmadı yamasa óshirip taslanǵan.")
    except PeerIdInvalid:
        await status.edit_text(
            "⚠️ Fayldı sizge jiberiw ushın Telegram akkauntıńızdıń username-i kerek. Telegram sazlawlarında username ornatıp, qayta urınıń."
        )
    except Exception:
        error = traceback.format_exc()
        logger.error("Media júklewde qátelik:\n%s", error)
        await status.edit_text(
            "Házir bul xızmet waqıtsha islemey tur. Keyinirek qayta urınıp kóriń."
        )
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
