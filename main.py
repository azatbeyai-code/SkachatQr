import asyncio
import base64
import hashlib
import logging
import json
import os
import re
import subprocess
import tempfile
import traceback
import glob
import html
from datetime import datetime, timezone

import yt_dlp
from pathlib import Path

import imageio_ffmpeg

from aiogram import Bot, Dispatcher, F
from aiogram.client.telegram import TelegramAPIServer
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    BotCommand, BotCommandScopeChat, BotCommandScopeDefault,
    CallbackQuery, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup, Message,
    KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove,
)
from dotenv import load_dotenv
from pyrogram import Client, raw, utils
from pyrogram.errors import MessageEmpty, MessageIdInvalid, PeerIdInvalid
from shazamio import Shazam
from trading import analyze_candles, ALLOWED_SYMBOLS, _fetch_closed_candles
from agent_reach_search import search_agent_reach

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
API_ID = int(os.getenv("API_ID", "0"))
API_HASH = os.getenv("API_HASH", "").strip()
SESSION_STRING = os.getenv("SESSION_STRING", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
APP_DIR = Path(__file__).parent
DATA_DIR = Path(os.getenv("SKACHATQR_DATA_DIR", "/data"))
try:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not os.access(DATA_DIR, os.W_OK):
        DATA_DIR = APP_DIR
except OSError:
    DATA_DIR = APP_DIR

SETTINGS_PATH = DATA_DIR / "settings.json"
LAST_VIDEOS_PATH = DATA_DIR / "last_videos.json"
SIGNAL_STATE_PATH = DATA_DIR / "xauusd_signal_state.json"
SIGNAL_HISTORY_PATH = DATA_DIR / "xauusd_signal_history.json"
LANGUAGES_PATH = DATA_DIR / "languages.json"
TEXTS = {
"kaa":{"choose":"🌐 Tilıńizdi tańlań:","welcome":"Assalawma aleykum, {name}! 👋\n\n✨ Kerekli nárseni tabıw endi ańsat!\nInstagram hám TikToktaǵı qızıqlı videolardı, YouTube jazbaların yamasa Telegramdaǵı postlardıńızdıń siltemesin jiberiń — bot sizge kerekli nusqasın tayarlap beredi.\n\n🎵 Qosıqtı tanıw — videodaǵı áwenge qulaq salıp, qosıqtıń atın tabadı.\n🎥 Video xabar — tańlaǵan videonı Telegramnıń domalaq video xabarına aylandıradı.\n🎧 Dawıstı bólek alıw — videodaǵı dawıstı audio etip beredi.\n\nSiltemeni jiberiń, qalǵanın bot ózi retlestiredi. Xızmetlerdi video kelgennen keyin tańlay alasız.","cancel":"❌ Biykar etiw","video":"📥 Video sizge tayarlanıp atır","file":"📥 Fayl sizge tayarlanıp atır","platform_status":"⏳ Silteme tekserilip, video tayarlanıp atır...","audio_prompt":"🎵 Videodaǵı dawıstı bólek jibereyinbe?","audio_yes":"🎵 Awa, kerek","audio_no":"❌ Kerek emes","video_note_prompt":"🎥 Bul videonı Telegramnıń domalaq video xabarı etip jiberip bereyinbe?","video_note_yes":"🎥 Awa, kerek","video_note_no":"❌ Kerek emes","video_note_too_long":"Keshiriń, bul video biraz uzın eken. Telegramnıń domalaq video xabarı qısqa bolıwı kerek, sonlıqtan sizge onıń bas bólimin ǵana tayarlap jiberemen. 🙂","video_note_sent":"Video xabar jiberildi!","language_saved":"✅ Til saqlandı!"},
"uz":{"choose":"🌐 Tilni tanlang:","welcome":"Assalomu alaykum, {name}! 👋\n\n📥 VIDEO VA MEDIA YUKLASH\nInstagram — Reels va ochiq postlar.\nTikTok — videolar.\nYouTube — video va audio.\nTelegram — kanal va postlardan media.\nBoshqa saytlar — Super Download.\n\n🎵 Audio qidirish — videodagi qo‘shiqni topadi va 5 ta variant beradi.\n🎥 Video xabar — oxirgi videoni Telegram video xabariga aylantiradi (60 soniyagacha).\n🎧 Audio skachat — oxirgi videodan MP3 ajratadi.\n\nHavolani yuboring — platforma avtomatik aniqlanadi. Xizmatlar pastdagi menyuda.","cancel":"❌ Bekor qilish","video":"📥 Video yuklanmoqda","file":"📥 Fayl yuklanmoqda","platform_status":"⏳ Havola tekshirilmoqda, media yuklanmoqda...","audio_prompt":"🎵 Videodan audio kerakmi?","audio_yes":"🎵 Ha, kerak","audio_no":"❌ Kerak emas","video_note_prompt":"🎥 Bu videoni Telegram dumaloq xabariga aylantirib beraymi?","video_note_yes":"🎥 Ha, kerak","video_note_no":"❌ Kerak emas","video_note_too_long":"Kechirasiz, bu video dumaloq xabar uchun biroz uzun ekan. Uning bosh qismini tayyorlab beraman. 🙂","video_note_sent":"Video xabar yuborildi!","language_saved":"✅ Til saqlandi!"},
"ru":{"choose":"🌐 Выберите язык:","welcome":"Здравствуйте, {name}! 👋\n\n📥 ЗАГРУЗКА ВИДЕО И МЕДИА\nInstagram — Reels и открытые публикации.\nTikTok — видео.\nYouTube — видео и аудио.\nTelegram — медиа из каналов и публикаций.\nДругие сайты — Super Download.\n\n🎵 Найти музыку — распознаёт песню в видео и предлагает 5 вариантов.\n🎥 Видеосообщение — превращает последнее видео в видеосообщение Telegram (до 60 секунд).\n🎧 Скачать аудио — извлекает MP3 из последнего видео.\n\nОтправьте ссылку — платформа определится автоматически. Функции доступны в меню ниже.","cancel":"❌ Отменить","video":"📥 Загружается видео","file":"📥 Загружается файл","platform_status":"⏳ Проверяю ссылку и загружаю медиа...","audio_prompt":"🎵 Извлечь аудио из видео?","audio_yes":"🎵 Да, нужно","audio_no":"❌ Не нужно","video_note_prompt":"🎥 Превратить это видео в круглое видеосообщение Telegram?","video_note_yes":"🎥 Да, нужно","video_note_no":"❌ Не нужно","video_note_too_long":"Извините, это видео немного длинное для круглого сообщения. Подготовлю только его начальную часть. 🙂","video_note_sent":"Видеосообщение отправлено!","language_saved":"✅ Язык сохранён!"}
}
TEXTS["kaa"].update({
    "search_prompt": "🔎 Izlew ushın sóz yamasa soraw jiberiń: /search",
    "search_working": "🔎 Internet, YouTube hám GitHub boyınsha izlep atırman...",
    "search_empty": "Bul soraw boyınsha nátiyje tabılmadı.",
    "search_unavailable": "Izlew xızmeti házir islemeydi. Keyinirek qayta urınıp kóriń.",
    "search_title": "🔎 IZLEW NÁTIYJELERI",
})
TEXTS["uz"].update({
    "search_prompt": "🔎 Qidirish uchun so‘z yoki savol yuboring: /search",
    "search_working": "🔎 Internet, YouTube va GitHub bo‘yicha qidiryapman...",
    "search_empty": "Bu so‘rov bo‘yicha natija topilmadi.",
    "search_unavailable": "Qidiruv xizmati hozir ishlamayapti. Keyinroq qayta urinib ko‘ring.",
    "search_title": "🔎 QIDIRUV NATIJALARI",
})
TEXTS["ru"].update({
    "search_prompt": "🔎 Отправьте слово или вопрос для поиска: /search",
    "search_working": "🔎 Ищу в интернете, YouTube и GitHub...",
    "search_empty": "По этому запросу ничего не найдено.",
    "search_unavailable": "Поиск сейчас недоступен. Попробуйте позже.",
    "search_title": "🔎 РЕЗУЛЬТАТЫ ПОИСКА",
})

TEXTS["kaa"].update({
    "logo_on":"Logo basıw ASHIQ","logo_off":"Logo basıw JAWIQ","admin_title":"⚙️ Admin basqarıw bólimi",
    "on":"ASHIQ ✅","off":"JAWIQ ⛔","on_action":"Endi jiberilgen videolarǵa logotip basıladı.",
    "off_action":"Endi videolarǵa logotip basılmaydı; original video ózgerissiz jiberiledi.",
    "admin_explain":"ASHIQ: logotip hám bot reklaması qosıladı.\nJAWIQ: ekewi de óshirilip, video original túrinde jiberiledi.\n\nTómendegi túymeler arqalı tańlań.",
    "logo_enabled":"Logotip basıw asıldı.","logo_disabled":"Logotip basıw óshirildi.",
    "admin_only":"Bul bólim tek admin ushın.","save_error":"Sazlamanı saqlawda qátelik.",
    "start_again":"⏳ Aldıńǵı video ele tayarlanıp atır. Tamam bolǵanınsha kútiń.",
    "wait":"⏳ Aldıńǵı video ele tayarlanıp atır. Tamam bolǵannan keyin jańa silteme jiberiń.",
    "checking":"⏳ Jazba tekserilip atır...","bad_link":"Telegram jazbasınıń durıs siltemesin jiberiń.\nMısalı: https://t.me/channel/123",
    "no_media":"Bul siltemeden alıwǵa bolatuǵın nárse tabılmadı.","audio_missing":"Audio tabılmadı.",
    "not_yours":"Bul soraw sizge tiyisli emes yamasa waqıtı ótken.","audio_sent":"Audio jiberildi! 🎵",
    "cancelled":"❌ Ámel biykar etildi.","cancel_started":"Ámel biykar etilip atır.",
    "nothing_cancel":"Biykar etiletuǵın ámel joq."
})
TEXTS["uz"].update({
    "logo_on":"Logotipni YOQISH","logo_off":"Logotipni O‘CHIRISH","admin_title":"⚙️ Admin boshqaruv bo‘limi",
    "on":"YOQILGAN ✅","off":"O‘CHIRILGAN ⛔","on_action":"Endi yuboriladigan videolarga logotip qo‘yiladi.",
    "off_action":"Endi videolarga logotip qo‘yilmaydi; original video o‘zgartirilmasdan yuboriladi.",
    "admin_explain":"YOQILGAN: logotip va bot reklamasi qo‘shiladi.\nO‘CHIRILGAN: ikkalasi ham o‘chadi, video original holatda yuboriladi.\n\nQuyidagi tugmalardan tanlang.",
    "logo_enabled":"Logotip yoqildi.","logo_disabled":"Logotip o‘chirildi.",
    "admin_only":"Bu bo‘lim faqat admin uchun.","save_error":"Sozlamani saqlashda xatolik.",
    "start_again":"⏳ Oldingi fayl yuklanmoqda. Tugashini kuting.",
    "wait":"⏳ Oldingi fayl hali yuklanmoqda. Tugagach, yangi havola yuboring.",
    "checking":"⏳ Post tekshirilmoqda...","bad_link":"Telegram postining to‘g‘ri havolasini yuboring.\nMasalan: https://t.me/channel/123",
    "no_media":"Bu havolada yuklab olish mumkin bo‘lgan media topilmadi.","audio_missing":"Audio topilmadi.",
    "not_yours":"Bu so‘rov sizga tegishli emas yoki muddati o‘tgan.","audio_sent":"Audio yuborildi! 🎵",
    "cancelled":"❌ Yuklash bekor qilindi.","cancel_started":"Yuklash bekor qilinmoqda.",
    "nothing_cancel":"Bekor qilinadigan yuklash yo‘q."
})
TEXTS["ru"].update({
    "logo_on":"Включить логотип","logo_off":"Выключить логотип","admin_title":"⚙️ Панель администратора",
    "on":"ВКЛЮЧЕНО ✅","off":"ВЫКЛЮЧЕНО ⛔","on_action":"На новые видео будет добавляться логотип.",
    "off_action":"Логотип добавляться не будет; видео отправляется без изменений.",
    "admin_explain":"ВКЛЮЧЕНО: добавляются логотип и реклама бота.\nВЫКЛЮЧЕНО: оба отключены, видео отправляется оригинальным.\n\nВыберите действие ниже.",
    "logo_enabled":"Логотип включён.","logo_disabled":"Логотип выключен.",
    "admin_only":"Этот раздел доступен только администратору.","save_error":"Ошибка сохранения настройки.",
    "start_again":"⏳ Предыдущий файл загружается. Дождитесь завершения.",
    "wait":"⏳ Предыдущий файл ещё загружается. Отправьте новую ссылку после завершения.",
    "checking":"⏳ Проверяю публикацию...","bad_link":"Отправьте корректную ссылку на публикацию Telegram.\nНапример: https://t.me/channel/123",
    "no_media":"По этой ссылке не найдено доступных для загрузки медиафайлов.","audio_missing":"Аудио не найдено.",
    "not_yours":"Этот запрос не принадлежит вам или срок его действия истёк.","audio_sent":"Аудио отправлено! 🎵",
    "cancelled":"❌ Загрузка отменена.","cancel_started":"Отменяю загрузку.",
    "nothing_cancel":"Нет активной загрузки для отмены."
})


TEXTS["kaa"].update({
    "video":"📥 Video júklenip atır","file":"📥 Fayl júklenip atır",
    "promo":"@SkachatQr_bot — kerekli videolar hám dawıslar bir jerde!",
    "super_download":"🌐 Super Download",
    "super_prompt":"🌐 Super Download tańlandı. Endi sayt yamasa fayl siltemesin jiberiń.",
    "super_start":"🌐 Silteme tekserilip, fayl sizge tayarlanıp atır...",
    "super_invalid":"Durıs http:// yamasa https:// siltemesin jiberiń.",
    "super_progress":"🌐 Fayl tayarlanıp atır"
})
TEXTS["uz"].update({
    "video":"📥 Video yuklanmoqda","file":"📥 Fayl yuklanmoqda",
    "promo":"@SkachatQr_bot — tez va qulay media yuklash!",
    "super_download":"🌐 Super Download",
    "super_prompt":"🌐 Super Download tanlandi. Endi sayt yoki fayl havolasini yuboring.",
    "super_start":"🌐 Havola tahlil qilinmoqda va fayl yuklanmoqda...",
    "super_invalid":"To‘g‘ri http:// yoki https:// havolasini yuboring.",
    "super_progress":"🌐 Fayl yuklanmoqda"
})
TEXTS["ru"].update({
    "video":"📥 Загружается видео","file":"📥 Загружается файл",
    "promo":"@SkachatQr_bot — быстрая и удобная загрузка медиа!",
    "super_download":"🌐 Super Download",
    "super_prompt":"🌐 Вы выбрали Super Download. Теперь отправьте ссылку на сайт или файл.",
    "super_start":"🌐 Анализирую ссылку и загружаю файл...",
    "super_invalid":"Отправьте корректную ссылку http:// или https://.",
    "super_progress":"🌐 Загружается файл"
})

def load_user_languages():
    try:
        data = json.loads(LANGUAGES_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}
user_languages = load_user_languages()
def tr(user_id, key):
    lang = user_languages.get(str(user_id), "kaa")
    return TEXTS.get(lang, TEXTS["kaa"]).get(key, TEXTS["kaa"].get(key, key))
def language_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Qaraqalpaqsha", callback_data="language:kaa")],
        [InlineKeyboardButton(text="O‘zbekcha", callback_data="language:uz")],
        [InlineKeyboardButton(text="Русский", callback_data="language:ru")],
    ])

async def save_user_language(user_id, language):
    user_languages[str(user_id)] = language
    temp = LANGUAGES_PATH.with_suffix(".json.tmp")
    temp.write_text(json.dumps(user_languages, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(LANGUAGES_PATH)



def load_last_video_requests() -> dict[int, int]:
    try:
        data = json.loads(LAST_VIDEOS_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {}
        return {int(user_id): int(message_id) for user_id, message_id in data.items()}
    except (FileNotFoundError, json.JSONDecodeError, OSError, TypeError, ValueError):
        return {}


last_video_requests = load_last_video_requests()


def remember_last_video_request(user_id: int, archive_message_id: int) -> None:
    last_video_requests[user_id] = archive_message_id
    temporary_path = LAST_VIDEOS_PATH.with_suffix(".json.tmp")
    try:
        temporary_path.write_text(
            json.dumps({str(key): value for key, value in last_video_requests.items()}, indent=2),
            encoding="utf-8",
        )
        temporary_path.replace(LAST_VIDEOS_PATH)
    except OSError:
        logger.exception("Could not persist last video for user %s; keeping it in memory.", user_id)



TEXTS["kaa"].update({
    "menu_after_video":"👇 Video tayın! Endi kerekli xızmetti tańlań:",
    "menu_song":"🎵 Qosıqtı tanıw",
    "menu_video_note":"🎥 Video xabar",
    "menu_audio_download":"🎧 Dawıstı alıw",
    "menu_main":"🏠 Bas menyuǵa qaytıw",
    "menu_need_video":"Aldın maǵan video jiberiń yamasa Telegram jazbasınıń siltemesin jiberiń.",
    "video_note_progress":"🎥 Video xabar tayarlanıp atır...\n{bar} {percent}%\n{done} / {total}  •  Qalıwı: ~{eta}",
    "video_note_uploading":"🎥 Video xabar tayar, Telegramǵa jiberilip atır...\n{bar} 95%\n{done} / {total}",
    "video_note_complete":"✅ Video xabar tayyar!\n{bar} 100%\n{total} / {total}"
})
TEXTS["uz"].update({
    "menu_after_video":"👇 Video yuklandi. Xizmatni tanlang:",
    "menu_song":"🎵 Audio qidirish",
    "menu_video_note":"🎥 Video xabar",
    "menu_audio_download":"🎧 Audioni yuklab olish",
    "menu_main":"🏠 Bosh menyuga qaytish",
    "menu_need_video":"Avval video yuklang yoki Telegram video havolasini yuboring.",
    "video_note_progress":"🎥 Video xabar tayyorlanmoqda...\n{bar} {percent}%\n{done} / {total}  •  Qolgan vaqt: ~{eta}",
    "video_note_uploading":"🎥 Video xabar tayyor, Telegramga yuborilmoqda...\n{bar} 95%\n{done} / {total}",
    "video_note_complete":"✅ Video xabar tayyor!\n{bar} 100%\n{total} / {total}"
})
TEXTS["ru"].update({
    "menu_after_video":"👇 Видео загружено. Выберите действие:",
    "menu_song":"🎵 Найти музыку",
    "menu_video_note":"🎥 Видеосообщение",
    "menu_audio_download":"🎧 Скачать аудио",
    "menu_main":"🏠 Главное меню",
    "menu_need_video":"Сначала загрузите видео или отправьте ссылку на видео в Telegram.",
    "video_note_progress":"🎥 Подготавливаю видеосообщение...\n{bar} {percent}%\n{done} / {total}  •  Осталось: ~{eta}",
    "video_note_uploading":"🎥 Видеосообщение готово, отправляю в Telegram...\n{bar} 95%\n{done} / {total}",
    "video_note_complete":"✅ Видеосообщение готово!\n{bar} 100%\n{total} / {total}"
})


def main_menu_keyboard(user_id: int | None = None) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=tr(user_id, "menu_song")),
                KeyboardButton(text=tr(user_id, "menu_video_note")),
                KeyboardButton(text=tr(user_id, "menu_audio_download")),
            ],
            [KeyboardButton(text=tr(user_id, "menu_main"))],
        ],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="Siltemeni jiberiń...",
    )


MENU_BUTTON_TEXTS = {
    TEXTS[language][key]
    for language in ("kaa", "uz", "ru")
    for key in ("menu_song", "menu_video_note", "menu_audio_download", "menu_main")
}


def load_watermark_setting() -> bool:
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        return bool(data.get("watermark_enabled", False))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        # Missing settings must never turn the logo on unexpectedly.
        return False


watermark_enabled = load_watermark_setting()


def save_watermark_setting(enabled: bool) -> None:
    # Atomic replace prevents a partially written settings file on restart.
    temporary_path = SETTINGS_PATH.with_suffix(".json.tmp")
    temporary_path.write_text(
        json.dumps({"watermark_enabled": enabled}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary_path.replace(SETTINGS_PATH)
# A numeric channel ID can override this private invite link in FadeHost.
ARCHIVE_CHANNEL = os.getenv("ARCHIVE_CHANNEL_ID", "").strip() or "https://t.me/+Sk9qJ5FMT6kwMTNi"

if not BOT_TOKEN or not API_ID or not API_HASH or not SESSION_STRING:
    raise RuntimeError("BOT_TOKEN, API_ID, API_HASH hám SESSION_STRING environment variables kerek.")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("skachatqr")

bot_session = AiohttpSession()
bot = Bot(token=BOT_TOKEN, session=bot_session)
dp = Dispatcher()
user_client = None
archive_chat_id = None
active_downloads: dict[int, asyncio.Task] = {}
pending_audio_requests: dict[int, int] = {}  # archive audio message ID -> requesting user ID
pending_video_note_requests: dict[int, int] = {}  # archive video message ID -> requesting user ID
pending_song_choices: dict[tuple[int, int], list[dict]] = {}
active_menu_actions: dict[int, str] = {}
error_report_groups: dict[tuple[int, str], dict] = {}
error_report_locks: dict[tuple[int, str], asyncio.Lock] = {}
copyable_errors: dict[int, str] = {}  # archive traceback message ID -> full traceback
PLATFORM_URL_RE = re.compile(r"https?://(?:www\.)?(?:youtube\.com|youtu\.be|m\.youtube\.com|instagram\.com|tiktok\.com|vm\.tiktok\.com|vt\.tiktok\.com)/[^\s]+", re.IGNORECASE)



async def report_error_to_archive(
    service: str,
    message: Message,
    error_text: str,
    user_id_override: int | None = None,
) -> None:
    """Group duplicate failures per user/service and keep each unique traceback copyable."""
    if not archive_chat_id:
        logger.error("Cannot archive error report: archive channel is unavailable. %s", error_text)
        return

    user = message.from_user
    user_id = user_id_override or (user.id if user else message.chat.id)
    user_name = user.full_name if user and user_id_override is None else f"User {user_id}"
    username = f"@{user.username}" if user and user.username and user_id_override is None else "joq"
    request_text = (message.text or message.caption or "Media/tekst joq").strip()
    request_id = f"{message.chat.id}_{message.message_id}"
    key = (user_id, service)
    lock = error_report_locks.setdefault(key, asyncio.Lock())
    traceback_text = (error_text or "Qátelik maǵlıwmatı joq.").strip()
    signature = hashlib.sha256(traceback_text.encode("utf-8", errors="replace")).hexdigest()

    def header_text(group: dict) -> str:
        repeats = sum(max(0, item["count"] - 1) for item in group["errors"].values())
        return (
            "🚨 BOT QÁTЕLIGI — JÍYNALǴAN ESAP\n"
            f"Xızmet: {service}\n"
            f"Paydalanıwshı: {user_name} ({username})\n"
            f"User ID: {user_id}\n"
            f"Chat ID: {message.chat.id}\n"
            f"Sońǵı buyırtpa ID: {request_id}\n"
            f"Sońǵı soraw: {request_text[:350]}\n"
            f"Ózgeshe qátelikler: {len(group['errors'])}\n"
            f"Qaytalaniwlar: {repeats}\n"
            "Tolıq TRACEBACK xabarları tómende berilgen."
        )

    def split_trace(value: str, limit: int = 1800) -> list[str]:
        chunks: list[str] = []
        current = ""
        for line in value.splitlines(keepends=True):
            while len(line) > limit:
                if current:
                    chunks.append(current)
                    current = ""
                chunks.append(line[:limit])
                line = line[limit:]
            if len(current) + len(line) > limit:
                if current:
                    chunks.append(current)
                current = line
            else:
                current += line
        if current:
            chunks.append(current)
        return chunks or ["Qátelik maǵlıwmatı joq."]

    async with lock:
        now = asyncio.get_running_loop().time()
        group = error_report_groups.get(key)
        if group and now - group["created_at"] > 6 * 60 * 60:
            group = None
        if group is None:
            group = {"created_at": now, "errors": {}, "header_message_id": None}
            error_report_groups[key] = group

        known_error = group["errors"].get(signature)
        if known_error:
            known_error["count"] += 1
            if group["header_message_id"]:
                try:
                    await bot.edit_message_text(
                        chat_id=archive_chat_id,
                        message_id=group["header_message_id"],
                        text=header_text(group),
                        parse_mode=None,
                        disable_web_page_preview=True,
                    )
                except TelegramBadRequest:
                    logger.debug("Grouped error summary is no longer editable.")
            return

        group["errors"][signature] = {"count": 1}
        try:
            if not group["header_message_id"]:
                header = await bot.send_message(
                    chat_id=archive_chat_id,
                    text=header_text(group),
                    parse_mode=None,
                    disable_web_page_preview=True,
                )
                group["header_message_id"] = header.message_id
            else:
                try:
                    await bot.edit_message_text(
                        chat_id=archive_chat_id,
                        message_id=group["header_message_id"],
                        text=header_text(group),
                        parse_mode=None,
                        disable_web_page_preview=True,
                    )
                except TelegramBadRequest:
                    header = await bot.send_message(
                        chat_id=archive_chat_id,
                        text=header_text(group),
                        parse_mode=None,
                        disable_web_page_preview=True,
                    )
                    group["header_message_id"] = header.message_id

            error_number = len(group["errors"])
            trace_chunks = split_trace(traceback_text)
            for index, chunk in enumerate(trace_chunks, start=1):
                prefix = f"TRACEBACK #{error_number} | {service}\n"
                if index > 1:
                    prefix = f"TRACEBACK #{error_number} — DAWAMI {index}\n"
                markup = None
                if index == len(trace_chunks):
                    markup = InlineKeyboardMarkup(inline_keyboard=[[
                        InlineKeyboardButton(
                            text="📋 Qátelikti kóshiriw / Copy error",
                            callback_data="copy_error",
                        )
                    ]])
                sent_trace = await bot.send_message(
                    chat_id=archive_chat_id,
                    text=f"{html.escape(prefix)}\n<pre><code>{html.escape(chunk)}</code></pre>",
                    parse_mode="HTML",
                    disable_web_page_preview=True,
                    reply_to_message_id=group["header_message_id"],
                    allow_sending_without_reply=True,
                    reply_markup=markup,
                )
                if index == len(trace_chunks):
                    copyable_errors[sent_trace.message_id] = traceback_text
        except Exception:
            logger.exception("Qátelikti arxiv kanalına toparlap jiberiw múmkin bolmadı.")
            logger.error("Original traceback for %s: %s", service, traceback_text)


@dp.callback_query(F.data == "copy_error")
async def copy_error_handler(callback: CallbackQuery) -> None:
    if not ADMIN_ID or callback.from_user.id != ADMIN_ID:
        await callback.answer("Bul túyme tek admin ushın.", show_alert=True)
        return
    source_message_id = callback.message.message_id if callback.message else 0
    error_text = copyable_errors.get(source_message_id)
    if not error_text:
        await callback.answer("Qátelik mátini tabılmadı. Arxivtegi xabardıń ózinen kóshirip alıń.", show_alert=True)
        return
    try:
        chunks = [error_text[i:i + 3800] for i in range(0, len(error_text), 3800)] or ["Qátelik maǵlıwmatı joq."]
        for index, chunk in enumerate(chunks, start=1):
            prefix = f"📋 QÁTЕLIKTI KÓSHIRIW ({index}/{len(chunks)})\\n" if len(chunks) > 1 else "📋 QÁTЕLIKTI KÓSHIRIW\\n"
            await bot.send_message(chat_id=ADMIN_ID, text=prefix + chunk, parse_mode=None)
        await callback.answer("Tolıq qátelik jeke xabarǵa jiberildi.")
    except Exception:
        logger.exception("Could not send copied traceback to admin.")
        await callback.answer("Qátelikti jiberiw múmkin bolmadı.", show_alert=True)


async def safe_delete_message(message: Message | None) -> bool:
    """Delete a bot message without treating an already-missing message as an error."""
    if message is None:
        return False
    try:
        await message.delete()
        return True
    except TelegramBadRequest as exc:
        detail = str(exc).lower()
        if "message to delete not found" in detail or "message can't be deleted" in detail:
            logger.debug("Message %s was already absent or cannot be deleted; skipping.", message.message_id)
            return False
        raise


async def safe_edit_message(message: Message | None, text: str) -> bool:
    """Edit a progress message only while it still exists."""
    if message is None:
        return False
    try:
        await message.edit_text(text, reply_markup=None)
        return True
    except TelegramBadRequest as exc:
        detail = str(exc).lower()
        if "message to edit not found" in detail or "message is not modified" in detail:
            logger.debug("Progress message %s is no longer editable.", message.message_id)
            return False
        raise


def format_clock(seconds: float) -> str:
    value = max(0, int(seconds))
    return f"{value // 60:02d}:{value % 60:02d}"


async def run_ffmpeg_with_progress(
    command: list[str],
    status: Message,
    total_duration: float,
    user_id: int,
) -> None:
    """Run FFmpeg and show percentage, processed duration and estimated time left."""
    command = command[:-1] + ["-progress", "pipe:1", "-nostats", command[-1]]
    process = await asyncio.create_subprocess_exec(
        *command,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stderr_task = asyncio.create_task(process.stderr.read())
    loop = asyncio.get_running_loop()
    started = loop.time()
    last_edit = 0.0
    processed_seconds = 0.0
    try:
        while True:
            raw_line = await process.stdout.readline()
            if not raw_line:
                break
            line = raw_line.decode("utf-8", errors="replace").strip()
            if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                try:
                    processed_seconds = max(0.0, int(line.split("=", 1)[1]) / 1_000_000)
                except ValueError:
                    continue
                now = loop.time()
                percent = min(99, int(processed_seconds * 100 / max(total_duration, 1)))
                if now - last_edit >= 1.0 or percent >= 99:
                    elapsed = max(0.1, now - started)
                    speed = processed_seconds / elapsed if processed_seconds > 0 else 0
                    remaining = (
                        max(0.0, total_duration - processed_seconds) / speed
                        if speed > 0 else 0
                    )
                    text = tr(user_id, "video_note_progress").format(
                        bar=progress_bar(percent),
                        percent=percent,
                        done=format_clock(processed_seconds),
                        total=format_clock(total_duration),
                        eta=format_clock(remaining),
                    )
                    try:
                        await status.edit_text(text, reply_markup=None)
                    except TelegramRetryAfter as exc:
                        await asyncio.sleep(min(float(exc.retry_after), 2.0))
                    except TelegramBadRequest as exc:
                        if "message is not modified" not in str(exc).lower():
                            logger.debug("Video-note progress edit skipped: %s", exc)
                    last_edit = now
        return_code = await process.wait()
        stderr = await stderr_task
        if return_code != 0:
            raise RuntimeError(
                "FFmpeg video-note conversion failed: "
                + stderr.decode("utf-8", errors="replace")[-2000:]
            )
    except asyncio.CancelledError:
        if process.returncode is None:
            process.kill()
            await process.wait()
        if not stderr_task.done():
            stderr_task.cancel()
        raise
    if not status:
        return
    try:
        await status.edit_text(
            tr(user_id, "video_note_uploading").format(
                bar=progress_bar(95),
                done=format_clock(total_duration),
                total=format_clock(total_duration),
            ),
            reply_markup=None,
        )
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            logger.debug("Could not show video-note upload status: %s", exc)

def cancel_keyboard(user_id: int | None = None) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=tr(user_id, "cancel"), callback_data="cancel_download")
    ]])


def progress_bar(percent: float, width: int = 12) -> str:
    filled = min(width, max(0, int(percent * width / 100)))
    return "▰" * filled + "▱" * (width - filled)


progress_last_percent: dict[int, int] = {}
progress_locks: dict[int, asyncio.Lock] = {}


async def update_progress(status: Message, phase: str, current: int, total: int):
    if not total:
        return
    percent = max(0, min(100, int(current * 100 / total)))
    message_id = status.message_id
    lock = progress_locks.setdefault(message_id, asyncio.Lock())
    async with lock:
        previous = progress_last_percent.get(message_id, -1)
        if percent <= previous or (percent < 100 and previous >= 0 and percent - previous < 2):
            return
        progress_text = f"{tr(status.chat.id, phase)} ⏬\n{progress_bar(percent)} {percent}%"
        try:
            await status.edit_text(progress_text, reply_markup=cancel_keyboard(status.chat.id))
            progress_last_percent[message_id] = percent
        except TelegramRetryAfter as exc:
            await asyncio.sleep(min(float(exc.retry_after), 3.0))
            try:
                await status.edit_text(progress_text, reply_markup=cancel_keyboard(status.chat.id))
                progress_last_percent[message_id] = percent
            except Exception:
                logger.debug("Progress retry failed for message %s.", message_id, exc_info=True)
        except TelegramBadRequest as exc:
            if "message is not modified" not in str(exc).lower():
                logger.debug("Progress update rejected for message %s: %s", message_id, exc)
        except Exception:
            logger.debug("Progress update failed for message %s.", message_id, exc_info=True)


async def resolve_archive_channel():
    """Resolve the configured private invite link to its numeric channel ID."""
    value = ARCHIVE_CHANNEL
    if value.lstrip("-").isdigit():
        return int(value)

    if "t.me/+" in value or "joinchat/" in value:
        # Pyrogram/Pyrofork exposes CheckChatInvite through its raw API;
        # Client.check_chat_invite() does not exist.
        match = re.search(r"(?:t\.me/\+|t\.me/joinchat/)([A-Za-z0-9_-]+)", value)
        if not match:
            raise ValueError("Arxiv kanal invite siltemesi durıs emes.")
        invite_hash = match.group(1)
        invite = await user_client.invoke(
            raw.functions.messages.CheckChatInvite(hash=invite_hash)
        )
        already_joined_chat = getattr(invite, "chat", None)
        if already_joined_chat:
            # CheckChatInvite returns a raw MTProto channel with its bare ID.
            # Bot API requires the marked -100... channel ID instead.
            channel_id = utils.get_peer_id(
                raw.types.PeerChannel(channel_id=already_joined_chat.id)
            )
            return channel_id
        chat = await user_client.join_chat(value)
        return chat.id

    chat = await user_client.get_chat(value)
    return chat.id


async def add_video_watermark(source: Path, output: Path, status: Message, duration: int = 0) -> Path:
    """Burn the bot logo into video without exposing watermark progress to users."""
    logo_b64 = Path(__file__).parent / "assets" / "skachatqr_logo.png.b64"
    if not logo_b64.is_file():
        raise FileNotFoundError(f"Watermark logo asset missing: {logo_b64}")
    logo_path = output.with_name("skachatqr_watermark.png")
    logo_path.write_bytes(base64.b64decode(logo_b64.read_text(encoding="ascii").strip()))
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    vf = (
        "[1:v]scale=w=120:h=-1,"
        "format=rgba,colorchannelmixer=aa=0.78[wm];"
        "[0:v][wm]overlay=x=W-w-24:y=H-h-24:format=auto,format=yuv420p[v]"
    )
    cmd = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-noautorotate",
        "-i", str(source), "-i", str(logo_path), "-filter_complex", vf,
        "-map", "[v]", "-map", "0:a?", "-map_metadata", "0",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "10",
        "-profile:v", "high", "-pix_fmt", "yuv420p", "-c:a", "copy",
        "-movflags", "+faststart", "-progress", "pipe:1", "-nostats", str(output),
    ]
    try:
        await update_progress(status, "video", 45, 100)
        process = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
        )
        output_lines = []
        last_watermark_percent = 45
        async for raw_line in process.stdout:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if line.startswith("out_time_ms=") and duration > 0:
                try:
                    elapsed = int(line.split("=", 1)[1]) / 1_000_000
                    percent = min(84, 45 + int(elapsed * 40 / duration))
                    if percent >= last_watermark_percent + 2:
                        last_watermark_percent = percent
                        await update_progress(status, "video", percent, 100)
                except ValueError:
                    pass
            elif line and not line.startswith(("frame=", "fps=", "bitrate=", "total_size=", "out_time=", "dup_frames=", "drop_frames=", "speed=", "progress=")):
                output_lines.append(line)
                output_lines = output_lines[-20:]
        return_code = await process.wait()
        if return_code:
            raise RuntimeError("FFmpeg watermark processing failed: " + "\n".join(output_lines)[-2500:])
    except asyncio.CancelledError:
        if "process" in locals() and process.returncode is None:
            process.kill()
            await process.wait()
        raise
    finally:
        try:
            logo_path.unlink(missing_ok=True)
        except Exception:
            logger.warning("Could not remove temporary watermark logo.", exc_info=True)
    if not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError("Watermarked video output was not created.")
    return output


async def make_iphone_compatible_video(source: Path, output: Path) -> Path:
    """Create a broadly iPhone-compatible MP4 while preserving frame size and aspect ratio.

    Always encode video as H.264/yuv420p and audio as AAC. Remuxing alone is
    insufficient when the source uses an unsupported codec inside an MP4/MOV.
    """
    target = output.with_suffix(".mp4")
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(source),
        "-map", "0:v:0", "-map", "0:a:0?",
        "-map_metadata", "0",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-tag:v", "avc1",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        str(target),
    ]
    result = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    _, error = await result.communicate()
    if result.returncode != 0 or not target.is_file() or target.stat().st_size == 0:
        target.unlink(missing_ok=True)
        raise RuntimeError(
            "iPhone-compatible H.264/AAC conversion failed: "
            + error.decode("utf-8", errors="replace")[-2000:]
        )
    return target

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
    chat_id = int(f"-100{private_channel_id}") if private_channel_id else username
    return chat_id, int(message_id)



# Five markets: four Binance Spot pairs and XAUUSD from the BiQuote broker/CFD feed.
GOAL_SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "XAUUSD"]
GOAL_SYMBOL_LABELS = {
    "BTCUSDT": "₿ BTC",
    "ETHUSDT": "Ξ ETH",
    "SOLUSDT": "◎ SOL",
    "XRPUSDT": "XRP",
    "XAUUSD": "🥇 OLTIN (XAUUSD)",
}
GOAL_INTERVALS = ["5m", "15m", "30m", "1h", "4h"]

GOAL_TEXT = {
    "kaa": {
        "choose": "📊 Trading bazarın tańlań:",
        "timeframe": "⏱ Analiz ushın waqıt aralıǵın tańlań:",
        "wait": "⏳ Shamlar hám indikatorlar analiz etilip atır...",
        "long": "🟢 LONG — joqarıǵa háreket belgileri",
        "short": "🔴 SHORT — tómenge háreket belgileri",
        "hold": "🟡 SIGNAL JOQ — házir kútiw jaqsıraq",
        "error": "⚠️ Bazardan maǵlıwmat alıw múmkin bolmadı. Keyinirek qayta urınıń.",
        "disclaimer": "Bul texnikalıq analiz, payda kepilligi emes. % — indikatorlar sáykesligi, utıw itimallıǵı emes. Kriptoda SHORT ushın futures/margin esabı kerek; spotta SHORT ashılmaydı. Riskti ózińiz basqarıń.",
        "forecast": "🧭 Indikatorlar sáykesligi",
        "entry": "🎯 Kiriw usınısı",
        "stop": "🛑 Stop-loss",
        "tp1": "✅ Birinshi paydanı bekitıw (TP1)",
        "tp2": "✅ Ekinshi maqset (TP2)",
        "wait_entry": "⏸ Házir poziciya ashpań — anıq signal joq.",
        "gold_note": "🥇 OLTIN: XAUUSD — oltin/USD broker CFD narxi. Maǵlıwmat BiQuote feedinen alınadı; birjadaǵı spot narx emes."
    },
    "uz": {
        "choose": "📊 Trading bozorini tanlang:",
        "timeframe": "⏱ Tahlil uchun vaqt oralig‘ini tanlang:",
        "wait": "⏳ Shamlar va indikatorlar tahlil qilinmoqda...",
        "long": "🟢 LONG — yuqoriga harakat belgilari",
        "short": "🔴 SHORT — pastga harakat belgilari",
        "hold": "🟡 SIGNAL YO‘Q — hozir kutish ma’qul",
        "error": "⚠️ Bozordan ma’lumot olib bo‘lmadi. Keyinroq qayta urinib ko‘ring.",
        "disclaimer": "Bu texnik tahlil, foyda kafolati emas. % — indikatorlar mosligi, yutish ehtimoli emas. Kriptoda SHORT ochish uchun futures/margin hisobi kerak; spot bozorda SHORT ochilmaydi. Xavfni o‘zingiz boshqaring.",
        "forecast": "🧭 Indikatorlar mosligi",
        "entry": "🎯 Kirish tavsiyasi",
        "stop": "🛑 Stop-loss",
        "tp1": "✅ Birinchi foydani yopish (TP1)",
        "tp2": "✅ Ikkinchi maqsad (TP2)",
        "wait_entry": "⏸ Hozir pozitsiya ochmang — aniq signal yo‘q.",
        "gold_note": "🥇 OLTIN: XAUUSD — oltin/USD broker CFD narxi. Ma’lumot BiQuote oqimidan olinadi; birjadagi spot narx emas."
    },
    "ru": {
        "choose": "📊 Выберите рынок:",
        "timeframe": "⏱ Выберите таймфрейм для анализа:",
        "wait": "⏳ Анализирую свечи и индикаторы...",
        "long": "🟢 LONG — признаки движения вверх",
        "short": "🔴 SHORT — признаки движения вниз",
        "hold": "🟡 НЕТ СИГНАЛА — лучше подождать",
        "error": "⚠️ Не удалось получить рыночные данные. Попробуйте позже.",
        "disclaimer": "Это технический анализ, не гарантия прибыли. % — согласованность индикаторов, а не вероятность выигрыша. Для SHORT по криптовалюте нужен фьючерсный или маржинальный счёт; на споте SHORT не открывается. Контролируйте риск.",
        "forecast": "🧭 Согласованность индикаторов",
        "entry": "🎯 Рекомендуемый вход",
        "stop": "🛑 Stop-loss",
        "tp1": "✅ Зафиксировать первую цель (TP1)",
        "tp2": "✅ Вторая цель (TP2)",
        "wait_entry": "⏸ Пока не открывайте позицию — чёткого сигнала нет.",
        "gold_note": "🥇 ЗОЛОТО: XAUUSD — брокерская CFD-котировка золота к доллару США из потока BiQuote, не биржевая спотовая цена."
    },
}

GOAL_LABELS = {
    "kaa": {
        "analyst": "📊 KÓP WAQIT ARALIǴI BOYINSHA BAZAR TAHLILI",
        "price": "💰 Házirgi narx", "confirm": "🧭 Tastıyıqlaw",
        "higher_tf": "joqarı timeframe", "adx": "📐 ADX(14)",
        "source": "🌐 Maǵlıwmat deregi", "rsi": "📈 RSI(14)",
        "pattern": "🕯 Sham úlgisi", "ema": "📊 EMA 9/21/50",
        "macd": "〽️ MACD", "support": "📍 Qollap-quwatlaw",
        "resistance": "📍 Qarshılıq", "volume": "📦 Sawda kólemi",
        "tick_volume": "Tick volume", "reasons": "Tahlil sebepleri",
        "mixed": "Indikatorlar aralas",
    },
    "uz": {
        "analyst": "📊 KO‘P VAQT ORALIQLI BOZOR TAHLILI",
        "price": "💰 Joriy narx", "confirm": "🧭 Tasdiq",
        "higher_tf": "yuqori timeframe", "adx": "📐 ADX(14)",
        "source": "🌐 Ma’lumot manbasi", "rsi": "📈 RSI(14)",
        "pattern": "🕯 Sham tahlili", "ema": "📊 EMA 9/21/50",
        "macd": "〽️ MACD", "support": "📍 Qo‘llab-quvvatlash",
        "resistance": "📍 Qarshilik", "volume": "📦 Bozor hajmi",
        "tick_volume": "Tick volume", "reasons": "Tahlil sabablari",
        "mixed": "Indikatorlar aralash",
    },
    "ru": {
        "analyst": "📊 МУЛЬТИТАЙМФРЕЙМНЫЙ АНАЛИЗ РЫНКА",
        "price": "💰 Текущая цена", "confirm": "🧭 Подтверждение",
        "higher_tf": "старший таймфрейм", "adx": "📐 ADX(14)",
        "source": "🌐 Источник данных", "rsi": "📈 RSI(14)",
        "pattern": "🕯 Анализ свечи", "ema": "📊 EMA 9/21/50",
        "macd": "〽️ MACD", "support": "📍 Поддержка",
        "resistance": "📍 Сопротивление", "volume": "📦 Объём рынка",
        "tick_volume": "Тиковый объём", "reasons": "Причины анализа",
        "mixed": "Смешанные индикаторы",
    },
}


def goal_label(user_id: int, key: str) -> str:
    language = user_languages.get(str(user_id), "kaa")
    return GOAL_LABELS.get(language, GOAL_LABELS["kaa"])[key]


def goal_text(user_id: int, key: str) -> str:
    language = user_languages.get(str(user_id), "kaa")
    return GOAL_TEXT.get(language, GOAL_TEXT["kaa"])[key]


GOAL_REASON_LABELS = {
    "kaa": {
        "EMA 9/21/50 trend bullish": "EMA 9/21/50 joqarı baǵdarda",
        "EMA 9/21/50 trend bearish": "EMA 9/21/50 tómen baǵdarda",
        "EMA trend is mixed": "EMA baǵdarı aralas",
        "MACD bullish": "MACD joqarı baǵdardı qollaydı",
        "MACD bearish": "MACD tómen baǵdardı qollaydı",
        "ADX unavailable": "ADX maǵlıwmatı joq",
        "Volume confirms the latest move": "Sawda kólemi házirgi háreketti tastıyıqlaydı",
        "Volume confirmation is weak": "Sawda kólemi tastıyıqlawı kúshsiz",
        "Price is overextended from EMA21; wait for pullback": "Baha EMA21-den uzaqlasqan; qaytıwın kútiń",
        "Trend strength is too weak": "Trend kúshi jetkiliksiz",
        "RSI is stretched; entry risk is elevated": "RSI shekke jaqın; kiriw qáwpi joqarı",
        "Bullish Engulfing": "Ósiwdi qamtıwshı sham",
        "Bearish Engulfing": "Túsimdi qamtıwshı sham",
        "Hammer": "Balǵa shamı",
        "Shooting Star": "Juldız shamı",
        "Doji": "Doji shamı",
        "No clear pattern": "Anıq sham úlgisi joq",
    },
    "uz": {
        "EMA 9/21/50 trend bullish": "EMA 9/21/50 yuqoriga yo‘nalgan",
        "EMA 9/21/50 trend bearish": "EMA 9/21/50 pastga yo‘nalgan",
        "EMA trend is mixed": "EMA yo‘nalishi aralash",
        "MACD bullish": "MACD yuqoriga harakatni qo‘llaydi",
        "MACD bearish": "MACD pastga harakatni qo‘llaydi",
        "ADX unavailable": "ADX ma’lumoti yo‘q",
        "Volume confirms the latest move": "Savdo hajmi so‘nggi harakatni tasdiqlaydi",
        "Volume confirmation is weak": "Savdo hajmi tasdig‘i kuchsiz",
        "Price is overextended from EMA21; wait for pullback": "Narx EMA21 dan uzoqlashgan; qaytishini kuting",
        "Trend strength is too weak": "Trend kuchi yetarli emas",
        "RSI is stretched; entry risk is elevated": "RSI chegaraga yaqin; kirish xavfi yuqori",
        "Bullish Engulfing": "Yuqoriga yutuvchi sham",
        "Bearish Engulfing": "Pastga yutuvchi sham",
        "Hammer": "Bolg‘a sham",
        "Shooting Star": "Otuvchi yulduz sham",
        "Doji": "Doji sham",
        "No clear pattern": "Aniq sham shakli yo‘q",
    },
    "ru": {
        "EMA 9/21/50 trend bullish": "EMA 9/21/50 направлены вверх",
        "EMA 9/21/50 trend bearish": "EMA 9/21/50 направлены вниз",
        "EMA trend is mixed": "Направление EMA смешанное",
        "MACD bullish": "MACD подтверждает движение вверх",
        "MACD bearish": "MACD подтверждает движение вниз",
        "ADX unavailable": "Данные ADX недоступны",
        "Volume confirms the latest move": "Объём подтверждает последнее движение",
        "Volume confirmation is weak": "Подтверждение объёмом слабое",
        "Price is overextended from EMA21; wait for pullback": "Цена далеко от EMA21; дождитесь отката",
        "Trend strength is too weak": "Сила тренда недостаточна",
        "RSI is stretched; entry risk is elevated": "RSI близок к экстремуму; риск входа повышен",
        "Bullish Engulfing": "Бычье поглощение",
        "Bearish Engulfing": "Медвежье поглощение",
        "Hammer": "Молот",
        "Shooting Star": "Падающая звезда",
        "Doji": "Доджи",
        "No clear pattern": "Чёткого свечного паттерна нет",
    },
}


def goal_reason(user_id: int, reason: str) -> str:
    language = user_languages.get(str(user_id), "kaa")
    translations = GOAL_REASON_LABELS.get(language, GOAL_REASON_LABELS["kaa"])
    if reason.startswith("ADX "):
        return f"ADX: {reason[4:]}"
    timeframe_match = re.fullmatch(r"(5m|15m|30m|1h|4h|1d): (LONG|SHORT|WAIT)", reason)
    if timeframe_match:
        frame, direction = timeframe_match.groups()
        direction_text = {
            "kaa": {"LONG": "joqarı", "SHORT": "tómen", "WAIT": "signal joq"},
            "uz": {"LONG": "yuqoriga", "SHORT": "pastga", "WAIT": "signal yo‘q"},
            "ru": {"LONG": "вверх", "SHORT": "вниз", "WAIT": "нет сигнала"},
        }.get(language, {}).get(direction, direction)
        return f"{frame}: {direction_text}"
    return translations.get(reason, reason)


def goal_symbols_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=GOAL_SYMBOL_LABELS[symbol], callback_data=f"goal_symbol:{symbol}")
         for symbol in GOAL_SYMBOLS[:2]],
        [InlineKeyboardButton(text=GOAL_SYMBOL_LABELS[symbol], callback_data=f"goal_symbol:{symbol}")
         for symbol in GOAL_SYMBOLS[2:4]],
        [InlineKeyboardButton(text=GOAL_SYMBOL_LABELS[GOAL_SYMBOLS[4]], callback_data=f"goal_symbol:{GOAL_SYMBOLS[4]}")],
    ])


def goal_timeframe_keyboard(symbol: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=interval, callback_data=f"goal_tf:{symbol}:{interval}")
         for interval in GOAL_INTERVALS[:3]],
        [InlineKeyboardButton(text=interval, callback_data=f"goal_tf:{symbol}:{interval}")
         for interval in GOAL_INTERVALS[3:]],
    ])


def _goal_price(value):
    if value is None:
        return "—"
    return f"{value:,.6f}".rstrip("0").rstrip(".")


def _signal_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _signal_elapsed(started_at: str) -> str:
    try:
        seconds = max(0, int((datetime.now(timezone.utc) - datetime.fromisoformat(started_at)).total_seconds()))
    except (TypeError, ValueError):
        seconds = 0
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours} soat {minutes} daqiqa" if hours else f"{minutes} daqiqa"


def _load_signal_state() -> dict:
    try:
        data = json.loads(SIGNAL_STATE_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "active" in data:
            return data
        if isinstance(data, dict):
            return {"last_direction": data.get("direction", "WAIT"), "active": None}
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass
    return {"last_direction": "WAIT", "active": None}


def _save_signal_state(state: dict) -> None:
    temporary_path = SIGNAL_STATE_PATH.with_suffix(".json.tmp")
    temporary_path.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    temporary_path.replace(SIGNAL_STATE_PATH)


def _save_signal_history(item: dict) -> None:
    try:
        history = json.loads(SIGNAL_HISTORY_PATH.read_text(encoding="utf-8"))
        if not isinstance(history, list):
            history = []
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        history = []
    history.append(item)
    temporary_path = SIGNAL_HISTORY_PATH.with_suffix(".json.tmp")
    temporary_path.write_text(json.dumps(history[-100:], ensure_ascii=False), encoding="utf-8")
    temporary_path.replace(SIGNAL_HISTORY_PATH)


def _candle_touches_zone(candle, low: float, high: float) -> bool:
    return candle[1] >= low and candle[2] <= high


async def _notify_signal(text: str) -> None:
    await bot.send_message(ADMIN_ID, text, parse_mode="HTML")


async def _update_active_signal(state: dict, result: dict, candle) -> None:
    active = state.get("active")
    if not active:
        return

    direction = active["direction"]
    status = active["status"]
    now = _signal_now()
    elapsed = _signal_elapsed(active["created_at"])

    if list(candle) == active.get("last_processed_candle"):
        return
    active["last_processed_candle"] = list(candle)

    if status == "WAIT_ENTRY":
        if _candle_touches_zone(candle, active["entry_low"], active["entry_high"]):
            active["status"] = "IN_TRADE"
            active["entered_at"] = now
            active["entry_candle"] = list(candle)
            await _notify_signal(
                f"🎯 <b>XAUUSD — ZONA ISHLADI!</b>\n"
                f"{'🟢 BUY' if direction == 'LONG' else '🔴 SELL'} zonaga narx kirdi.\n"
                f"⏱ Signal kutish vaqti: <b>{elapsed}</b>\n"
                f"📍 Zona: <code>{_goal_price(active['entry_low'])} – {_goal_price(active['entry_high'])}</code>\n"
                f"Endi TP va SL natijasi kuzatilmoqda."
            )
        elif (datetime.now(timezone.utc) - datetime.fromisoformat(active["created_at"])).total_seconds() >= 3600:
            active["status"] = "EXPIRED"
            active["finished_at"] = now
            active["result"] = "Zona 60 daqiqada ishlamadi"
            _save_signal_history(active)
            await _notify_signal(
                f"⌛ <b>XAUUSD zona muddati tugadi</b>\n"
                f"{'BUY' if direction == 'LONG' else 'SELL'} zonaga narx kirmadi.\n"
                f"Faol kutish vaqti: <b>{elapsed}</b>. Signal bekor qilindi."
            )
            state["active"] = None
        return

    if status != "IN_TRADE":
        return

    # Do not judge the same candle that first touched the entry zone.
    if list(candle) == active.get("entry_candle"):
        return

    high, low = candle[1], candle[2]
    if direction == "LONG":
        stop_hit = low <= active["stop"]
        tp1_hit = high >= active["target1"]
        tp2_hit = high >= active["target2"]
    else:
        stop_hit = high >= active["stop"]
        tp1_hit = low <= active["target1"]
        tp2_hit = low <= active["target2"]

    # If a single 5m candle spans both SL and TP, record the conservative SL outcome.
    if stop_hit:
        active["status"] = "STOP"
        active["finished_at"] = now
        active["result"] = "SL"
        active["duration"] = _signal_elapsed(active["entered_at"])
        _save_signal_history(active)
        await _notify_signal(
            f"🛑 <b>XAUUSD — STOP-LOSS</b>\n"
            f"Signal zonaga kirgandan keyin <b>{active['duration']}</b> davom etdi.\n"
            f"Prognoz: TP1/TP2 ga yetmadi. Risk chegarasi ishga tushdi."
        )
        state["active"] = None
        return

    if tp1_hit and not active.get("tp1_reached"):
        active["tp1_reached"] = True
        active["tp1_at"] = now
        active["tp1_duration"] = _signal_elapsed(active["entered_at"])
        await _notify_signal(
            f"✅ <b>XAUUSD — TP1 BAJARILDI!</b>\n"
            f"⏱ Kirishdan TP1 gacha: <b>{active['tp1_duration']}</b>\n"
            f"TP2 va yakuniy natijani kuzatishda davom etaman."
        )

    if tp2_hit:
        active["status"] = "TP2"
        active["finished_at"] = now
        active["result"] = "TP2"
        active["duration"] = _signal_elapsed(active["entered_at"])
        _save_signal_history(active)
        await _notify_signal(
            f"🏆 <b>XAUUSD — TP2 BAJARILDI!</b>\n"
            f"⏱ Kirishdan maqsadgacha: <b>{active['duration']}</b>\n"
            f"🎯 Prognoz to‘liq bajarildi."
        )
        state["active"] = None
    elif tp1_hit:
        _save_signal_state(state)


async def xauusd_signal_watcher() -> None:
    """Monitor XAUUSD M5 signals, entry-zone duration, TP and SL outcomes."""
    if not ADMIN_ID:
        logger.warning("XAUUSD alerts are disabled because ADMIN_ID is not configured.")
        return

    state = _load_signal_state()
    while True:
        try:
            result = await asyncio.to_thread(
                analyze_candles, "XAUUSD", "5m", include_candles=True
            )
            candles = result.pop("_candles")
            candle = candles[-1]
            direction = result.get("direction", "WAIT")
            active = state.get("active")

            if active:
                await _update_active_signal(state, result, candle)
                active = state.get("active")

            if active and direction in {"LONG", "SHORT"} and direction != active["direction"]:
                elapsed = _signal_elapsed(active["created_at"])
                active["status"] = "INVALIDATED"
                active["finished_at"] = _signal_now()
                active["result"] = "Signal tasdig‘i yo‘qoldi"
                _save_signal_history(active)
                await _notify_signal(
                    f"⚠️ <b>XAUUSD signal bekor qilindi</b>\n"
                    f"{'BUY' if active['direction'] == 'LONG' else 'SELL'} zonasi yopildi.\n"
                    f"Signal kuzatuvda bo‘lgan vaqt: <b>{elapsed}</b>."
                )
                state["active"] = None
                active = None

            if direction in {"LONG", "SHORT"} and result.get("signal_quality") == "confirmed":
                if direction != state.get("last_direction", "WAIT") and not state.get("active"):
                    active = {
                        "direction": direction,
                        "created_at": _signal_now(),
                        "status": "WAIT_ENTRY",
                        "price": result["price"],
                        "entry_low": result["entry_low"],
                        "entry_high": result["entry_high"],
                        "stop": result["stop"],
                        "target1": result["target1"],
                        "target2": result["target2"],
                        "tp1_reached": False,
                        "last_processed_candle": list(candle),
                    }
                    state["active"] = active
                    state["last_direction"] = direction
                    heading = "🟢 BUY" if direction == "LONG" else "🔴 SELL"
                    risk = abs(result["entry"] - result["stop"])
                    rr1 = abs(result["target1"] - result["entry"]) / risk if risk else 0
                    rr2 = abs(result["target2"] - result["entry"]) / risk if risk else 0
                    rsi_value = result.get("rsi")
                    rsi_text = f"{rsi_value:.1f}" if rsi_value is not None else "—"
                    confirmation = f"{result.get('confirmation_count', 0)}/{result.get('confirmation_total', 0)}"
                    strength = result.get("confidence", 0)
                    strength_label = "KUCHLI" if strength >= 80 else "YAXSHI"
                    await _notify_signal("\n".join([
                        f"<b>🚨 XAUUSD · M5 — {heading}</b>",
                        f"🧠 Setup sifati: <b>{strength_label}</b> · tasdiq kuchi {strength}/100",
                        f"🧭 Yuqori timeframe tasdig‘i: <b>{confirmation}</b>",
                        f"💰 Hozirgi narx: <code>{_goal_price(result['price'])}</code>",
                        f"🎯 <b>KIRISH ZONASI</b>: <code>{_goal_price(result['entry_low'])} – {_goal_price(result['entry_high'])}</code>",
                        f"🛑 Stop-loss: <code>{_goal_price(result['stop'])}</code>",
                        f"✅ TP1: <code>{_goal_price(result['target1'])}</code> · R:R 1:{rr1:.1f}",
                        f"🏁 TP2: <code>{_goal_price(result['target2'])}</code> · R:R 1:{rr2:.1f}",
                        "",
                        f"📊 RSI: <b>{rsi_text}</b> · ADX: <b>{result['adx']:.1f}</b>",
                        f"🕯 Pattern: <b>{html.escape(str(result.get('pattern', '—')))}</b>",
                        "",
                        "⏳ Narx zonaga yetganda alohida xabar beraman. Zona 60 daqiqada ishlamasa, signal bekor qilinadi.",
                        "ℹ️ Tasdiq kuchi yutuq ehtimoli emas; bu avtomatik tahlil ko‘rsatkichi.",
                    ]))
            elif direction == "WAIT" and not state.get("active"):
                state["last_direction"] = "WAIT"

            _save_signal_state(state)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("XAUUSD M5 signal/outcome watcher failed; it will retry.")
        await asyncio.sleep(60)


@dp.message(Command("debug"))
async def debug_handler(message: Message) -> None:
    if not message.from_user or not ADMIN_ID or message.from_user.id != ADMIN_ID:
        await message.answer("Bu buyruq faqat admin uchun.")
        return

    lines = ["🔎 <b>SkachatQr diagnostikasi</b>"]
    lines.append(f"BOT_TOKEN: {'OK' if BOT_TOKEN else 'YO‘Q'}")
    lines.append(f"API_ID: {'OK' if API_ID else 'YO‘Q'}")
    lines.append(f"API_HASH: {'OK' if API_HASH else 'YO‘Q'}")
    lines.append(f"SESSION_STRING: {'OK' if SESSION_STRING else 'YO‘Q'}")

    try:
        me = await bot.get_me()
        lines.append("Telegram Bot API: OK")
        if ADMIN_ID == me.id:
            lines.append("ADMIN_ID: XATO — botning ID raqami admin sifatida kiritilgan")
        else:
            lines.append("ADMIN_ID: OK")
    except Exception as exc:
        me = None
        lines.append(f"Telegram Bot API: XATO ({type(exc).__name__})")

    lines.append(f"Pyrogram user client: {'OK' if user_client and user_client.is_connected else 'UZILGAN'}")
    if archive_chat_id and me:
        try:
            member = await bot.get_chat_member(archive_chat_id, me.id)
            archive_ok = member.status in {"administrator", "creator"}
            lines.append(f"Arxiv kanal: {'OK — admin' if archive_ok else 'XATO — bot admin emas'}")
        except Exception as exc:
            lines.append(f"Arxiv kanal: XATO ({type(exc).__name__})")
    else:
        lines.append("Arxiv kanal: HALI ANIQLANMAGAN")

    lines.append(f"Ma'lumotlar papkasi: {'YOZISH MUMKIN' if os.access(DATA_DIR, os.W_OK) else 'YOZISH MUMKIN EMAS'}")
    watcher = next(
        (task for task in asyncio.all_tasks() if task.get_name() == "xauusd-m5-signal-watcher"),
        None,
    )
    lines.append(
        "XAUUSD kuzatuvchisi: "
        + ("ISHLAYAPTI" if watcher and not watcher.done() else "ISHLAMAYAPTI")
    )

    try:
        result = await asyncio.wait_for(
            asyncio.to_thread(analyze_candles, "XAUUSD", "5m"),
            timeout=42,
        )
        lines.append(
            f"XAUUSD feed (5m/15m/1h): OK — {result.get('direction', 'WAIT')} "
            f"({result.get('signal_quality', 'unknown')})"
        )
    except Exception as exc:
        lines.append(f"XAUUSD feed (5m/15m/1h): XATO ({type(exc).__name__}: {html.escape(str(exc)[:180])})")

    await message.answer("\n".join(lines), parse_mode="HTML")


@dp.message(Command("signalstats"))
async def signal_stats_handler(message: Message):
    if not message.from_user or message.from_user.id != ADMIN_ID or not ADMIN_ID:
        return
    try:
        history = json.loads(SIGNAL_HISTORY_PATH.read_text(encoding="utf-8"))
        if not isinstance(history, list):
            history = []
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        history = []
    entered = [item for item in history if item.get("entered_at")]
    tp1 = sum(1 for item in entered if item.get("tp1_reached"))
    tp2 = sum(1 for item in entered if item.get("result") == "TP2")
    stopped = sum(1 for item in entered if item.get("result") == "SL")
    rate = round(tp1 * 100 / len(entered)) if entered else 0
    recent = ["• {} — {}".format(item.get("direction", "?"), item.get("result", item.get("status", "?"))) for item in reversed(history[-5:])]
    await message.answer("\n".join([
        "<b>📊 XAUUSD signal natijalari</b>",
        "Kuzatilgan signallar: <b>{}</b>".format(len(history)),
        "TP1 ga yetgan: <b>{}</b> | TP2: <b>{}</b>".format(tp1, tp2),
        "SL: <b>{}</b>".format(stopped),
        "TP1 bajarilish darajasi: <b>{}%</b>".format(rate),
        "",
        "<b>Oxirgi 5 signal:</b>",
        *(recent or ["Hali natijalar yo‘q."]),
    ]), parse_mode="HTML")

@dp.message(Command("goal"))
async def goal_command_handler(message: Message):
    await message.answer(goal_text(message.from_user.id, "choose"), reply_markup=goal_symbols_keyboard())


@dp.callback_query(F.data.startswith("goal_symbol:"))
async def goal_symbol_handler(callback: CallbackQuery):
    symbol = callback.data.split(":", 1)[1].upper()
    if symbol not in GOAL_SYMBOLS:
        await callback.answer()
        return
    await callback.message.edit_text(
        f"{GOAL_SYMBOL_LABELS[symbol]} · {symbol}\n\n{goal_text(callback.from_user.id, 'gold_note') if symbol == 'XAUUSD' else ''}\n{goal_text(callback.from_user.id, 'timeframe')}",
        reply_markup=goal_timeframe_keyboard(symbol),
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("goal_tf:"))
async def goal_timeframe_handler(callback: CallbackQuery):
    try:
        _, symbol, interval = callback.data.split(":", 2)
    except ValueError:
        await callback.answer()
        return
    if symbol not in GOAL_SYMBOLS or interval not in GOAL_INTERVALS:
        await callback.answer()
        return
    await callback.answer()
    status = callback.message
    try:
        await status.edit_text(goal_text(callback.from_user.id, "wait"))
        result = await asyncio.to_thread(analyze_candles, symbol, interval)
        direction = result["direction"]
        heading_key = "long" if direction == "LONG" else "short" if direction == "SHORT" else "hold"
        rsi_text = f"{result['rsi']:.1f}" if result["rsi"] is not None else "—"
        reasons = "\n".join(f"• {goal_reason(callback.from_user.id, reason)}" for reason in result["reasons"]) or f"• {goal_label(callback.from_user.id, 'mixed')}"
        lines = [
            f"<b>{goal_label(callback.from_user.id, 'analyst')}</b>",
            f"<b>{GOAL_SYMBOL_LABELS[symbol]}</b> · {symbol} · {interval}",
            goal_text(callback.from_user.id, heading_key),
            f"{goal_label(callback.from_user.id, 'price')}: <code>{_goal_price(result['price'])}</code>",
            f"{goal_text(callback.from_user.id, 'forecast')}: <b>{str(result['confidence']) + '%' if direction != 'WAIT' else '—'}</b>",
            f"{goal_label(callback.from_user.id, 'confirm')}: <b>{result['confirmation_count']}/{result['confirmation_total']}</b> {goal_label(callback.from_user.id, 'higher_tf')}",
            f"{goal_label(callback.from_user.id, 'adx')}: <b>{result['adx']:.1f}</b>" if result['adx'] is not None else f"{goal_label(callback.from_user.id, 'adx')}: —",
            f"{goal_label(callback.from_user.id, 'source')}: <b>{result['data_source']}</b>",
            f"{goal_label(callback.from_user.id, 'rsi')}: <b>{rsi_text}</b>",
            f"{goal_label(callback.from_user.id, 'pattern')}: <b>{goal_reason(callback.from_user.id, result['pattern'])}</b>",
            f"{goal_label(callback.from_user.id, 'ema')}: <code>{_goal_price(result['ema9'])} / {_goal_price(result['ema21'])} / {_goal_price(result['ema50'])}</code>",
            f"{goal_label(callback.from_user.id, 'macd')}: <code>{_goal_price(result['macd'])}</code> · Signal: <code>{_goal_price(result['macd_signal'])}</code>",
            f"{goal_label(callback.from_user.id, 'support')}: <code>{_goal_price(result['support'])}</code>",
            f"{goal_label(callback.from_user.id, 'resistance')}: <code>{_goal_price(result['resistance'])}</code>",
            f"{goal_label(callback.from_user.id, 'tick_volume') if result['volume_kind'] == 'tick volume' else goal_label(callback.from_user.id, 'volume')}: <b>{result['volume_ratio']:.2f}x</b> o‘rtacha",
        ]
        if direction != "WAIT":
            lines.extend([
                f"{goal_text(callback.from_user.id, 'entry')}: <code>{_goal_price(result['entry_low'])} – {_goal_price(result['entry_high'])}</code>",
                f"{goal_text(callback.from_user.id, 'stop')}: <code>{_goal_price(result['stop'])}</code>",
                f"{goal_text(callback.from_user.id, 'tp1')}: <code>{_goal_price(result['target1'])}</code> ({result['target1_pct']:+.2f}%)",
                f"{goal_text(callback.from_user.id, 'tp2')}: <code>{_goal_price(result['target2'])}</code> ({result['target2_pct']:+.2f}%)",
            ])
        else:
            lines.append(goal_text(callback.from_user.id, "wait_entry"))
        lines.extend(["", f"<b>{goal_label(callback.from_user.id, 'reasons')}:</b>", reasons, "", goal_text(callback.from_user.id, "disclaimer")])
        await status.edit_text("\n".join(lines), parse_mode="HTML", reply_markup=goal_symbols_keyboard())
    except Exception:
        error = traceback.format_exc()
        logger.exception("Trading /goal analysis failed.")
        try:
            await status.edit_text(goal_text(callback.from_user.id, "error"), reply_markup=goal_symbols_keyboard())
        except Exception:
            pass
        await report_error_to_archive("Trading /goal", status, error, callback.from_user.id)


@dp.message(CommandStart())
async def start_handler(message: Message):
    user_id = message.from_user.id if message.from_user else message.chat.id
    if user_id in active_downloads:
        await message.answer(tr(user_id, "start_again"))
        return
    if str(user_id) not in user_languages:
        await message.answer(tr(user_id, "choose"), reply_markup=language_keyboard())
        return
    display_name = message.from_user.full_name if message.from_user else "dos"
    await message.answer(
        tr(user_id, "welcome").format(name=display_name)
        + ("\n\n📢 " + tr(user_id, "promo") if watermark_enabled else ""),
        reply_markup=ReplyKeyboardRemove(),
    )


@dp.message(Command("language"))
async def language_command_handler(message: Message):
    user_id = message.from_user.id if message.from_user else message.chat.id
    await message.answer(tr(user_id, "choose"), reply_markup=language_keyboard())


@dp.message(Command("search"))
async def search_command_handler(message: Message):
    if not message.from_user:
        return
    user_id = message.from_user.id
    parts = (message.text or "").split(maxsplit=1)
    query = parts[1].strip() if len(parts) > 1 else ""
    if not query:
        await message.answer(tr(user_id, "search_prompt"))
        return

    status = await message.answer(tr(user_id, "search_working"))
    try:
        results, failed_sources = await asyncio.to_thread(search_agent_reach, query)
        if not results:
            key = "search_unavailable" if len(failed_sources) == 3 else "search_empty"
            await status.edit_text(tr(user_id, key), disable_web_page_preview=True)
            return

        source_labels = {
            "web": "🌐 Web",
            "youtube": "▶️ YouTube",
            "github": "🐙 GitHub",
        }
        lines = [f"<b>{tr(user_id, 'search_title')}</b>", ""]
        for index, item in enumerate(results, start=1):
            title = html.escape(str(item.get("title") or "Result"))
            url = item.get("url")
            if url and str(url).startswith(("https://", "http://")):
                title = f'<a href="{html.escape(str(url), quote=True)}">{title}</a>'
            source = source_labels.get(item.get("source"), "🌐")
            lines.append(f"<b>{index}. {source}</b> · {title}")
            description = str(item.get("text") or "").strip()
            if description:
                lines.append(html.escape(description[:220]))
            lines.append("")
        await status.edit_text(
            "\n".join(lines).strip(),
            parse_mode="HTML",
            disable_web_page_preview=True,
        )
    except Exception:
        error = traceback.format_exc()
        logger.exception("Agent Reach /search failed.")
        try:
            await status.edit_text(tr(user_id, "search_unavailable"))
        except Exception:
            pass
        await report_error_to_archive("Agent Reach /search", status, error, user_id)


@dp.callback_query(F.data.startswith("language:"))
async def language_callback_handler(callback: CallbackQuery):
    language = callback.data.split(":", 1)[1]
    if language not in TEXTS:
        await callback.answer()
        return
    try:
        await save_user_language(callback.from_user.id, language)
    except OSError:
        logger.exception("Could not save language preference.")
        await callback.answer(tr(callback.from_user.id, "save_error"), show_alert=True)
        return
    if callback.message:
        await callback.message.edit_text(tr(callback.from_user.id, "language_saved"))
        await callback.message.answer(
            tr(callback.from_user.id, "welcome").format(name=callback.from_user.full_name)
            + ("\n\n📢 " + tr(callback.from_user.id, "promo") if watermark_enabled else ""),
            reply_markup=ReplyKeyboardRemove(),
        )
    await callback.answer()


def admin_keyboard(user_id: int | None = None) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=(("✅ " if watermark_enabled else "") + tr(user_id, "logo_on")),
            callback_data="admin_watermark_on",
        )],
        [InlineKeyboardButton(
            text=(("⛔ " if not watermark_enabled else "") + tr(user_id, "logo_off")),
            callback_data="admin_watermark_off",
        )],
    ])


def admin_status_text(user_id: int | None = None) -> str:
    state = tr(user_id, "on") if watermark_enabled else tr(user_id, "off")
    action = tr(user_id, "on_action") if watermark_enabled else tr(user_id, "off_action")
    return f"{tr(user_id, 'admin_title')}\n\n{state}\n{action}\n\n{tr(user_id, 'admin_explain')}"



TEXTS["kaa"].update({
    "song_prompt": "🎵 Videodaǵı qosıqtı tawıp bereyinbe?",
    "song_yes": "🎵 Qosıqtı tabıw",
    "song_no": "❌ Kerek emes",
    "song_searching": "🔎 Videodaǵı qosıq anıqlanıp atır...",
    "song_results": "🎵 Anıqlanǵan qosıq: {title} — {artist}\n\nÓzińizge sáykes nusqanı tańlań:",
    "song_not_found": "😕 Bul videodaǵı qosıqtı anıqlay almadım.",
    "song_downloading": "🎵 Tańlaǵan qosıǵıńız júklenip atır...",
    "song_sent": "✅ MP3 fayl jiberildi. Onı telefonda saqlap, basqa qosımshada da ashıwǵa boladı."
})
TEXTS["uz"].update({
    "song_prompt": "🎵 Videodagi qo‘shiqni topib beraymi?",
    "song_yes": "🎵 Qo‘shiqni topish",
    "song_no": "❌ Kerak emas",
    "song_searching": "🔎 Videodagi qo‘shiq aniqlanmoqda...",
    "song_results": "🎵 Aniqlangan qo‘shiq: {title} — {artist}\n\nO‘zingizga yoqqan variantni tanlang:",
    "song_not_found": "😕 Bu videodagi qo‘shiqni aniqlay olmadim.",
    "song_downloading": "🎵 Tanlangan qo‘shiq yuklanmoqda...",
    "song_sent": "✅ MP3 fayl yuborildi. Uni telefonga saqlab, boshqa ilovalarda ham ochishingiz mumkin."
})
TEXTS["ru"].update({
    "song_prompt": "🎵 Найти песню из видео?",
    "song_yes": "🎵 Найти песню",
    "song_no": "❌ Не нужно",
    "song_searching": "🔎 Определяю песню из видео...",
    "song_results": "🎵 Найденная песня: {title} — {artist}\n\nВыберите подходящую версию:",
    "song_not_found": "😕 Не удалось распознать песню в этом видео.",
    "song_downloading": "🎵 Загружаю выбранную песню...",
    "song_sent": "✅ MP3-файл отправлен. Его можно сохранить на телефон и открыть в других приложениях."
})


# Final user-facing copy in all supported languages.
TEXTS["kaa"].update({
 "welcome":"Assalawma aleykum, {name}! 👋\n\n✨ Kerekli nárseni tabıw endi ańsat!\nInstagram, TikTok, YouTube yamasa Telegram siltemesin jiberiń — bot sizge kerekli videonı tayarlap beredi. Basqa saytlar ushın Super Download xızmeti de bar.\n\n🎵 Qosıqtı tanıw — videodaǵı áwenge qulaq salıp, qosıqtıń atın tabadı.\n🎥 Domalaq video xabar — videonı Telegramnıń domalaq xabarı túrinde jiberedi.\n🎧 Dawıstı bólek alıw — videodaǵı dawıstı audio fayl etip beredi.\n🌐 Super Download — basqa saytlarǵa tiyisli siltemeler menen isleydi.\n\nVideo tayın bolǵannan keyin qosımsha xızmetlerden birin tańlay alasız.",
 "video":"📥 Video sizge tayarlanıp atır","file":"📥 Fayl sizge tayarlanıp atır",
 "platform_status":"⏳ Silteme tekserilip, video sizge jetkeriliwge tayarlanıp atır...",
 "audio_prompt":"🎵 Videodaǵı dawıstı bólek etip jiberip bereyinbe?",
 "video_note_prompt":"🎥 Bul videonı Telegramnıń domalaq video xabarı etip jiberip bereyinbe?",
 "video_note_too_long":"Keshiriń, bul video domalaq xabar ushın biraz uzın eken. Onıń bas bólimin ǵana tayarlap beremen. 🙂",
 "video_note_sent":"Domalaq video xabar jiberildi! ✅",
 "start_again":"⏳ Aldıńǵı video ele tayarlanıp atır. Tamam bolǵanınsha kútiń.",
 "wait":"⏳ Aldıńǵı video ele tayarlanıp atır. Tamam bolǵannan keyin jańa silteme jiberiń.",
 "no_media":"Bul siltemede alıwǵa bolatuǵın video yamasa fayl tabılmadı.",
 "audio_missing":"Dawıs tabılmadı.","audio_sent":"Dawıs faylı jiberildi! 🎵",
 "cancelled":"❌ Ámel biykar etildi.","cancel_started":"Ámel biykar etilip atır.","nothing_cancel":"Biykar etiletuǵın ámel joq.",
 "promo":"@SkachatQr_bot — kerekli video hám dawıslardı ańsat alıń!",
 "super_prompt":"🌐 Super Download tańlandı. Endi sayt yamasa fayl siltemesin jiberiń.",
 "super_start":"🌐 Silteme tekserilip, fayl sizge tayarlanıp atır...","super_progress":"🌐 Fayl tayarlanıp atır",
 "song_prompt":"🎵 Videodaǵı qosıqtı tawıp bereyinbe?","song_searching":"🔎 Videodaǵı qosıq anıqlanıp atır...",
 "song_results":"🎵 Anıqlanǵan qosıq: {title} — {artist}\n\nÓzińizge unagan nusqanı tańlań:",
 "song_downloading":"🎵 Tańlaǵan qosıǵıńız tayarlanıp atır...",
 "song_sent":"✅ Qosıq MP3 túrinde jiberildi. Onı telefonda saqlap, basqa qosımshalarda da tıńlay alasız.",
 "menu_after_video":"👇 Video tayın! Endi qaysı xızmet kerek ekenin tańlań:",
 "menu_song":"🎵 Qosıqtı tanıw","menu_video_note":"🎥 Domalaq video xabar","menu_audio_download":"🎧 Dawıstı bólek alıw",
 "menu_need_video":"Aldın video siltemesin jiberiń yamasa bot arqalı video alıń.",
 "video_note_progress":"🎥 Domalaq xabar tayarlanıp atır...\n{bar} {percent}%\n{done} / {total}  •  Qalıwı: ~{eta}",
 "video_note_uploading":"🎥 Domalaq xabar tayar, Telegramǵa jiberilip atır...\n{bar} 95%\n{done} / {total}",
 "video_note_complete":"✅ Domalaq video xabar tayın!\n{bar} 100%\n{total} / {total}",
 "audio_progress":"🎧 Dawıs faylı tayarlanıp atır...","audio_caption":"🎧 Videodan alınǵan dawıs","video_note_working":"🎥 Domalaq video xabar tayarlanıp atır..."
});
TEXTS["uz"].update({
 "welcome":"Assalomu alaykum, {name}! 👋\n\n✨ Kerakli videoni topish endi oson!\nInstagram, TikTok, YouTube yoki Telegram havolasini yuboring — bot videoni sizga tayyorlab beradi. Boshqa saytlar uchun Super Download ham mavjud.\n\n🎵 Qoʻshiqni tanish — videodagi musiqani aniqlaydi.\n🎥 Dumaloq video xabar — videoni Telegram dumaloq xabari shaklida yuboradi.\n🎧 Audioni ajratish — videodagi ovozni alohida audio fayl qilib beradi.\n🌐 Super Download — boshqa saytlardagi havolalar bilan ishlaydi.\n\nVideo tayyor boʻlgach, qoʻshimcha xizmatlardan birini tanlashingiz mumkin.",
 "video":"📥 Video siz uchun tayyorlanmoqda","file":"📥 Fayl siz uchun tayyorlanmoqda",
 "platform_status":"⏳ Havola tekshirilib, video sizga yuborish uchun tayyorlanmoqda...",
 "video_note_prompt":"🎥 Bu videoni Telegram dumaloq xabariga aylantirib beraymi?",
 "video_note_too_long":"Kechirasiz, bu video dumaloq xabar uchun biroz uzun ekan. Uning bosh qismini tayyorlab beraman. 🙂",
 "video_note_sent":"Dumaloq video xabar yuborildi! ✅",
 "start_again":"⏳ Oldingi video hali tayyorlanmoqda. Iltimos, tugashini kuting.",
 "wait":"⏳ Oldingi video hali tayyorlanmoqda. Tugagach, yangi havola yuboring.",
 "no_media":"Bu havolada olish mumkin boʻlgan video yoki fayl topilmadi.",
 "audio_missing":"Ovoz topilmadi.","audio_sent":"Audio fayl yuborildi! 🎵",
 "cancelled":"❌ Amal bekor qilindi.","cancel_started":"Amal bekor qilinmoqda.","nothing_cancel":"Bekor qilinadigan amal yoʻq.",
 "promo":"@SkachatQr_bot — kerakli video va ovozlarni oson oling!",
 "super_prompt":"🌐 Super Download tanlandi. Endi sayt yoki fayl havolasini yuboring.",
 "super_start":"🌐 Havola tekshirilib, fayl siz uchun tayyorlanmoqda...","super_progress":"🌐 Fayl tayyorlanmoqda",
 "song_prompt":"🎵 Videodagi qoʻshiqni topib beraymi?",
 "song_results":"🎵 Aniqlangan qoʻshiq: {title} — {artist}\n\nOʻzingizga yoqqan variantni tanlang:",
 "song_downloading":"🎵 Tanlangan qoʻshiq tayyorlanmoqda...",
 "song_sent":"✅ Qoʻshiq MP3 shaklida yuborildi. Uni telefoningizga saqlab, boshqa ilovalarda ham tinglashingiz mumkin.",
 "menu_after_video":"👇 Video tayyor! Endi kerakli xizmatni tanlang:",
 "menu_song":"🎵 Qoʻshiqni tanish","menu_video_note":"🎥 Dumaloq video xabar","menu_audio_download":"🎧 Audioni ajratish",
 "menu_need_video":"Avval video havolasini yuboring yoki bot orqali video oling.",
 "video_note_progress":"🎥 Dumaloq xabar tayyorlanmoqda...\n{bar} {percent}%\n{done} / {total}  •  Qoldi: ~{eta}",
 "video_note_uploading":"🎥 Dumaloq xabar tayyor, Telegramga yuborilmoqda...\n{bar} 95%\n{done} / {total}",
 "video_note_complete":"✅ Dumaloq video xabar tayyor!\n{bar} 100%\n{total} / {total}",
 "audio_progress":"🎧 Audio fayl tayyorlanmoqda...","audio_caption":"🎧 Videodan ajratilgan audio","video_note_working":"🎥 Dumaloq video xabar tayyorlanmoqda..."
});
TEXTS["ru"].update({
 "welcome":"Здравствуйте, {name}! 👋\n\n✨ Нужное видео теперь легко получить!\nОтправьте ссылку на Instagram, TikTok, YouTube или публикацию Telegram — бот подготовит видео для вас. Для других сайтов доступен Super Download.\n\n🎵 Распознавание музыки — определяет песню из видео.\n🎥 Видеосообщение — превращает видео в круглое сообщение Telegram.\n🎧 Извлечь аудио — отправляет звук из видео отдельным аудиофайлом.\n🌐 Super Download — работает со ссылками на другие сайты.\n\nКогда видео будет готово, сможете выбрать дополнительную функцию.",
 "platform_status":"⏳ Проверяю ссылку и готовлю видео для отправки...",
 "video_note_prompt":"🎥 Превратить это видео в круглое видеосообщение Telegram?",
 "video_note_too_long":"Извините, это видео немного длинное для круглого сообщения. Подготовлю только его начальную часть. 🙂",
 "video_note_sent":"Круглое видеосообщение отправлено! ✅",
 "start_again":"⏳ Предыдущее видео ещё готовится. Пожалуйста, дождитесь завершения.",
 "wait":"⏳ Предыдущее видео ещё готовится. Отправьте новую ссылку после завершения.",
 "no_media":"По этой ссылке не удалось найти видео или файл.",
 "audio_missing":"Аудио не найдено.","audio_sent":"Аудиофайл отправлен! 🎵",
 "cancelled":"❌ Действие отменено.","cancel_started":"Отменяю действие.","nothing_cancel":"Нет активного действия для отмены.",
 "promo":"@SkachatQr_bot — нужные видео и звук без лишних сложностей!",
 "super_prompt":"🌐 Вы выбрали Super Download. Теперь отправьте ссылку на сайт или файл.",
 "super_start":"🌐 Проверяю ссылку и подготавливаю файл для отправки...","super_progress":"🌐 Подготавливаю файл",
 "song_prompt":"🎵 Найти песню из видео?",
 "song_results":"🎵 Найденная песня: {title} — {artist}\n\nВыберите подходящую версию:",
 "song_downloading":"🎵 Подготавливаю выбранную песню...",
 "song_sent":"✅ Песня отправлена в формате MP3. Её можно сохранить на телефон и слушать в других приложениях.",
 "menu_after_video":"👇 Видео готово! Выберите нужную функцию:",
 "menu_song":"🎵 Распознать песню","menu_video_note":"🎥 Круглое видеосообщение","menu_audio_download":"🎧 Извлечь аудио",
 "menu_need_video":"Сначала отправьте ссылку на видео или получите видео через бота.",
 "video_note_progress":"🎥 Готовлю круглое сообщение...\n{bar} {percent}%\n{done} / {total}  •  Осталось: ~{eta}",
 "video_note_uploading":"🎥 Круглое сообщение готово, отправляю в Telegram...\n{bar} 95%\n{done} / {total}",
 "video_note_complete":"✅ Круглое видеосообщение готово!\n{bar} 100%\n{total} / {total}",
 "audio_progress":"🎧 Подготавливаю аудиофайл...","audio_caption":"🎧 Аудио из видео","video_note_working":"🎥 Подготавливаю круглое видеосообщение..."
});


async def set_watermark_setting(enabled: bool, callback: CallbackQuery) -> None:
    global watermark_enabled
    if not ADMIN_ID or callback.from_user.id != ADMIN_ID:
        await callback.answer(tr(callback.from_user.id, "admin_only"), show_alert=True)
        return
    try:
        save_watermark_setting(enabled)
    except OSError:
        logger.exception("Could not save watermark setting.")
        await callback.answer(tr(callback.from_user.id, "save_error"), show_alert=True)
        return

    watermark_enabled = enabled
    if callback.message:
        await callback.message.edit_text(
            admin_status_text(callback.from_user.id),
            reply_markup=admin_keyboard(callback.from_user.id),
        )
    await callback.answer(
        tr(callback.from_user.id, "logo_enabled" if enabled else "logo_disabled")
    )


@dp.message(Command("admin"))
async def admin_handler(message: Message):
    if not message.from_user or message.from_user.id != ADMIN_ID or not ADMIN_ID:
        return
    await message.answer(admin_status_text(message.from_user.id), reply_markup=admin_keyboard(message.from_user.id))


@dp.callback_query(F.data == "admin_watermark_on")
async def admin_watermark_on_handler(callback: CallbackQuery):
    await set_watermark_setting(True, callback)


@dp.callback_query(F.data == "admin_watermark_off")
async def admin_watermark_off_handler(callback: CallbackQuery):
    await set_watermark_setting(False, callback)


@dp.callback_query(F.data.startswith("audio_yes:"))
async def audio_yes_handler(callback: CallbackQuery):
    try:
        video_message_id = int(callback.data.split(":", 1)[1])
    except (ValueError, AttributeError):
        await callback.answer(tr(callback.from_user.id, "audio_missing"), show_alert=True)
        return
    if pending_audio_requests.get(video_message_id) != callback.from_user.id:
        await callback.answer(tr(callback.from_user.id, "not_yours"), show_alert=True)
        return
    try:
        with tempfile.TemporaryDirectory(prefix="skachatqr_audio_") as temp_dir:
            archived_video = await user_client.get_messages(archive_chat_id, video_message_id)
            video_path = await user_client.download_media(
                archived_video, file_name=f"{temp_dir}/"
            )
            if not video_path or not Path(video_path).is_file():
                raise RuntimeError("Archived video could not be downloaded for audio extraction.")
            audio_path = Path(temp_dir) / "extracted_audio.mp3"
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            audio_cmd = [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(video_path), "-vn", "-map", "0:a:0",
                "-codec:a", "libmp3lame", "-q:a", "2", str(audio_path),
            ]
            audio_result = await asyncio.create_subprocess_exec(
                *audio_cmd, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _, audio_error = await audio_result.communicate()
            if audio_result.returncode != 0 or not audio_path.is_file() or not audio_path.stat().st_size:
                raise RuntimeError(
                    "Audio extraction failed: " +
                    audio_error.decode("utf-8", errors="replace")[-2000:]
                )
            await bot.send_audio(
                chat_id=callback.message.chat.id,
                audio=FSInputFile(str(audio_path)),
                title="Extracted audio",
            )
        pending_audio_requests.pop(video_message_id, None)
        await safe_delete_message(callback.message)
        await callback.answer(tr(callback.from_user.id, "audio_sent"))
    except Exception:
        error = traceback.format_exc()
        logger.error("Could not deliver requested extracted audio:\\n%s", error)
        pending_audio_requests.pop(video_message_id, None)
        if callback.message:
            try:
                await safe_delete_message(callback.message)
            except Exception:
                logger.debug("Could not remove failed audio prompt.", exc_info=True)
            await report_error_to_archive("Audio jiberiw", callback.message, error, callback.from_user.id)
        await callback.answer()


@dp.callback_query(F.data.startswith("audio_no:"))
async def audio_no_handler(callback: CallbackQuery):
    try:
        audio_message_id = int(callback.data.split(":", 1)[1])
    except (ValueError, AttributeError):
        await callback.answer()
        return
    if pending_audio_requests.get(audio_message_id) != callback.from_user.id:
        await callback.answer(tr(callback.from_user.id, "not_yours"), show_alert=True)
        return
    pending_audio_requests.pop(audio_message_id, None)
    await safe_delete_message(callback.message)
    await callback.answer()


@dp.callback_query(F.data.startswith("video_note_yes:"))
async def video_note_yes_handler(callback: CallbackQuery):
    try:
        video_message_id = int(callback.data.split(":", 1)[1])
    except (ValueError, AttributeError):
        await callback.answer()
        return
    if pending_video_note_requests.get(video_message_id) != callback.from_user.id:
        await callback.answer(tr(callback.from_user.id, "not_yours"), show_alert=True)
        return

    try:
        with tempfile.TemporaryDirectory(prefix="skachatqr_video_note_") as temp_dir:
            archived_video = await user_client.get_messages(archive_chat_id, video_message_id)
            video_media = getattr(archived_video, "video", None)
            # Longer videos are intentionally trimmed to the first 60 seconds below.

            video_path = await user_client.download_media(archived_video, file_name=f"{temp_dir}/")
            if not video_path or not Path(video_path).is_file():
                raise RuntimeError("Archived video could not be downloaded for video-note conversion.")

            note_path = Path(temp_dir) / "video_note.mp4"
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            source_duration = float(getattr(video_media, "duration", 0) or 60)
            if source_duration > 60:
                await bot.send_message(callback.message.chat.id, tr(callback.from_user.id, "video_note_too_long"))
            note_duration = min(source_duration, 60.0)
            note_cmd = [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(video_path),
                "-vf", "scale=480:480:force_original_aspect_ratio=increase,crop=480:480",
                "-t", "60", "-r", "30", "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                "-movflags", "+faststart", str(note_path),
            ]
            await run_ffmpeg_with_progress(note_cmd, callback.message, note_duration, callback.from_user.id)
            if not note_path.is_file() or not note_path.stat().st_size:
                raise RuntimeError("Video-note conversion produced no output file.")

            await bot.send_video_note(
                chat_id=callback.message.chat.id,
                video_note=FSInputFile(str(note_path)),
            )
            await safe_edit_message(
                callback.message,
                tr(callback.from_user.id, "video_note_complete").format(
                    bar=progress_bar(100), total=format_clock(note_duration)
                ),
            )

        pending_video_note_requests.pop(video_message_id, None)
        await safe_delete_message(callback.message)
        await callback.answer(tr(callback.from_user.id, "video_note_sent"))
    except Exception:
        error = traceback.format_exc()
        logger.error("Could not deliver requested video note:\\n%s", error)
        pending_video_note_requests.pop(video_message_id, None)
        if callback.message:
            try:
                await safe_delete_message(callback.message)
            except Exception:
                logger.debug("Could not remove failed video-note prompt.", exc_info=True)
            await report_error_to_archive("Video xabar jiberiw", callback.message, error, callback.from_user.id)
        await callback.answer()


@dp.callback_query(F.data.startswith("video_note_no:"))
async def video_note_no_handler(callback: CallbackQuery):
    try:
        video_message_id = int(callback.data.split(":", 1)[1])
    except (ValueError, AttributeError):
        await callback.answer()
        return
    if pending_video_note_requests.get(video_message_id) != callback.from_user.id:
        await callback.answer(tr(callback.from_user.id, "not_yours"), show_alert=True)
        return
    pending_video_note_requests.pop(video_message_id, None)
    await safe_delete_message(callback.message)
    await callback.answer()



def youtube_search_options(temp_dir: str, download: bool = False) -> dict:
    return {
        "outtmpl": os.path.join(temp_dir, "song.%(ext)s"),
        "format": "bestaudio/best",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "skip_download": not download,
        "extract_flat": "in_playlist" if not download else False,
        "retries": 2,
        "fragment_retries": 2,
        "socket_timeout": 30,
        "extractor_args": {
            "youtube": {"player_client": ["mweb", "tv", "web_safari"]},
            "youtubepot-bgutilscript": {
                "server_home": [str(Path(__file__).parent / "bgutil-ytdlp-pot-provider" / "server")]
            },
        },
    }


@dp.callback_query(F.data.startswith("song_pick:"))
async def song_pick_handler(callback: CallbackQuery):
    try:
        _, video_id_text, index_text = callback.data.split(":", 2)
        video_message_id = int(video_id_text)
        index = int(index_text)
    except (ValueError, AttributeError):
        await callback.answer()
        return
    user_id = callback.from_user.id
    if user_id in active_menu_actions or user_id in active_downloads:
        await callback.answer()
        return
    active_menu_actions[user_id] = "song_download"
    choices = pending_song_choices.get((user_id, video_message_id), [])
    if index < 0 or index >= len(choices):
        active_menu_actions.pop(user_id, None)
        await callback.answer(tr(user_id, "not_yours"), show_alert=True)
        return

    selected = choices[index]
    await callback.answer()
    prompt = callback.message
    try:
        await safe_edit_message(prompt, tr(user_id, "song_downloading"))
        with tempfile.TemporaryDirectory(prefix="skachatqr_song_") as temp_dir:
            video_url = f"https://www.youtube.com/watch?v={selected['id']}"
            options = youtube_search_options(temp_dir, download=True)
            def download_song():
                with yt_dlp.YoutubeDL(options) as ydl:
                    return ydl.extract_info(video_url, download=True)
            await asyncio.to_thread(download_song)

            downloaded_files = [
                Path(path) for path in glob.glob(os.path.join(temp_dir, "*"))
                if os.path.isfile(path) and not path.endswith((".part", ".ytdl", ".json", ".jpg", ".webp", ".png"))
            ]
            if not downloaded_files:
                raise RuntimeError("Selected music result did not produce an audio file.")
            source_audio = max(downloaded_files, key=lambda path: path.stat().st_size)
            mp3_path = Path(temp_dir) / "selected_song.mp3"
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            convert_cmd = [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(source_audio), "-vn", "-codec:a", "libmp3lame",
                "-q:a", "2", str(mp3_path),
            ]
            process = await asyncio.create_subprocess_exec(
                *convert_cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            _, convert_error = await process.communicate()
            if process.returncode != 0 or not mp3_path.is_file() or not mp3_path.stat().st_size:
                raise RuntimeError("MP3 conversion failed: " + convert_error.decode("utf-8", errors="replace")[-1500:])

            safe_title = re.sub(r"[^A-Za-z0-9А-Яа-яЁёҚқҒғЎўҲҳӘәІіҢңӨөҮү -]", "", selected["title"]).strip()[:70] or "song"
            await bot.send_document(
                chat_id=callback.message.chat.id,
                document=FSInputFile(str(mp3_path), filename=f"{safe_title}.mp3"),
                caption=f"🎵 {selected['title']}" + (f" — {selected['artist']}" if selected.get("artist") else ""),
            )

        pending_song_choices.pop((user_id, video_message_id), None)
        await safe_delete_message(prompt)
    except Exception:
        error = traceback.format_exc()
        logger.error("Selected song download/delivery failed:\n%s", error)
        pending_song_choices.pop((user_id, video_message_id), None)
        try:
            await safe_delete_message(prompt)
        except Exception:
            pass
        await report_error_to_archive("Audio izlew hám júklew", prompt, error, user_id)
    finally:
        active_menu_actions.pop(user_id, None)


@dp.callback_query(F.data == "cancel_download")
async def cancel_download_handler(callback: CallbackQuery):
    user_id = callback.from_user.id
    task = active_downloads.get(user_id)
    if task and not task.done():
        task.cancel()
        await callback.answer(tr(user_id, "cancel_started"))
    else:
        await callback.answer(tr(user_id, "nothing_cancel"))



async def handle_platform_link(message: Message, url: str):
    """Download public Instagram/TikTok/YouTube video links."""
    user_id = message.from_user.id
    task = asyncio.current_task()
    active_downloads[user_id] = task
    status = await message.answer(tr(user_id, "platform_status"), reply_markup=cancel_keyboard(user_id))
    chat_action_task = asyncio.create_task(keep_chat_action(message.chat.id, ChatAction.TYPING))
    try:
        if not archive_chat_id:
            logger.error("Platform media request received but private archive channel is unavailable.")
            await safe_delete_message(status)
            return
        with tempfile.TemporaryDirectory(prefix="skachatqr_platform_") as temp_dir:
            loop = asyncio.get_running_loop()
            last_download_percent = {"value": 3}

            def progress_hook(data):
                if data.get("status") != "downloading":
                    return
                downloaded = data.get("downloaded_bytes") or 0
                total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
                if not total:
                    return
                percent = min(45, 5 + int(downloaded * 40 / total))
                if percent >= last_download_percent["value"] + 2:
                    last_download_percent["value"] = percent
                    loop.call_soon_threadsafe(
                        lambda p=percent: asyncio.create_task(
                            update_progress(status, "video", p, 100)
                        )
                    )

            options = {
                "outtmpl": os.path.join(temp_dir, "%(id)s.%(ext)s"),
                "format": "bestvideo*+bestaudio/best",
                # Download the best available streams; FFmpeg may remux them,
                # but no re-encoding or forced MP4 conversion is performed.
                "noplaylist": True,
                "quiet": True,
                "no_warnings": True,
                "retries": 2,
                "fragment_retries": 2,
                "socket_timeout": 25,
                "progress_hooks": [progress_hook],
            }
            # Apply the YouTube-specific transport and PO Token settings only to YouTube.
            # The recommended mweb client is paired with the cookies-free bgutil provider.
            if re.search(r"(?:youtube\.com|youtu\.be)", url, re.IGNORECASE):
                options.update({
                    "source_address": "0.0.0.0",  # Force IPv4; some hosts have unreliable IPv6 routes.
                    "retries": 3,
                    "fragment_retries": 5,
                    "extractor_retries": 3,
                    "socket_timeout": 35,
                })
                options["extractor_args"] = {
                    "youtube": {
                        # Keep the proven fallback clients: mweb uses PO tokens,
                        # while tv/web_safari can expose alternate playable formats.
                        "player_client": ["mweb", "tv", "web_safari"],
                    },
                    "youtubepot-bgutilscript": {
                        "server_home": [str(Path(__file__).parent / "bgutil-ytdlp-pot-provider" / "server")]
                    },
                }
            def download():
                with yt_dlp.YoutubeDL(options) as ydl:
                    return ydl.extract_info(url, download=True)
            await update_progress(status, "video", 5, 100)
            info = await asyncio.to_thread(download)
            files = [p for p in glob.glob(os.path.join(temp_dir, "*")) if os.path.isfile(p) and not p.endswith((".part", ".ytdl"))]
            if not files:
                raise RuntimeError("Platformadan media faylı alınbadı.")
            media_path = Path(max(files, key=os.path.getsize))
            if info.get("vcodec") == "none":
                raise RuntimeError("Bul siltemede video tabılmadı.")
            duration = int(round(info.get("duration") or 0))
            width = int(info.get("width") or 0)
            height = int(info.get("height") or 0)
            upload_path = media_path
            promo = tr(user_id, "promo") if watermark_enabled else None
            if watermark_enabled:
                upload_path = await add_video_watermark(media_path, Path(temp_dir) / "watermarked_video.mp4", status, duration)
            upload_path = await make_iphone_compatible_video(
                upload_path, Path(temp_dir) / "iphone_compatible_video.mp4"
            )
            await update_progress(status, "video", 88, 100)
            last_archive_percent = {"value": -2}

            async def archive_progress(current, total, *_):
                percent = int(current * 9 / total) if total else 0
                if percent >= last_archive_percent["value"] + 2 or current >= total:
                    last_archive_percent["value"] = percent
                    await update_progress(status, "video", 88 + percent, 100)

            archived = await user_client.send_video(
                archive_chat_id, str(upload_path), caption=None, duration=duration,
                width=width, height=height, supports_streaming=True,
                progress=archive_progress,
            )
            remember_last_video_request(user_id, archived.id)
            await update_progress(status, "video", 97, 100)
            await bot.copy_message(
                chat_id=message.chat.id, from_chat_id=archive_chat_id,
                message_id=archived.id, caption=promo,
            )
            await update_progress(status, "video", 100, 100)
        await safe_delete_message(status)
        await message.answer(tr(user_id, "menu_after_video"), reply_markup=main_menu_keyboard(user_id))
    except asyncio.CancelledError:
        try:
            await status.edit_text(tr(user_id, "cancelled"), reply_markup=None)
        except Exception:
            pass
    except Exception:
        error = traceback.format_exc()
        logger.error("Platformadan media júklewde qátelik:\n%s", error)
        # Technical failures are reported only to the private archive, never to the user chat or admin DM.
        try:
            await safe_delete_message(status)
        except Exception:
            logger.debug("Could not remove failed platform progress message.", exc_info=True)
        await report_error_to_archive("Instagram / TikTok / YouTube", message, error, user_id)
    finally:
        chat_action_task.cancel()
        try:
            await chat_action_task
        except asyncio.CancelledError:
            pass
        if active_downloads.get(user_id) is task:
            active_downloads.pop(user_id, None)


async def handle_super_download_link(message: Message, url: str):
    """Use yt-dlp's supported extractors and generic extractor for non-platform URLs."""
    user_id = message.from_user.id
    task = asyncio.current_task()
    active_downloads[user_id] = task
    status = await message.answer(
        tr(user_id, "super_start"),
        reply_markup=cancel_keyboard(user_id),
    )
    chat_action_task = asyncio.create_task(keep_chat_action(message.chat.id, ChatAction.TYPING))
    try:
        if not archive_chat_id:
            logger.error("Super Download requested but private archive channel is unavailable.")
            await safe_delete_message(status)
            return

        with tempfile.TemporaryDirectory(prefix="skachatqr_super_") as temp_dir:
            loop = asyncio.get_running_loop()
            last_download_percent = {"value": -2}

            def progress_hook(data):
                if data.get("status") != "downloading":
                    return
                downloaded = data.get("downloaded_bytes") or 0
                total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
                if not total:
                    return
                percent = min(85, int(downloaded * 85 / total))
                if percent >= last_download_percent["value"] + 2:
                    last_download_percent["value"] = percent
                    loop.call_soon_threadsafe(
                        lambda p=percent: asyncio.create_task(
                            update_progress(status, "super_progress", p, 100)
                        )
                    )

            options = {
                "outtmpl": os.path.join(temp_dir, "%(title).80s_%(id)s.%(ext)s"),
                "format": "bestvideo*+bestaudio/best",
                # Keep the original codecs; if streams need combining, yt-dlp remuxes without re-encoding.
                "noplaylist": True,
                "quiet": True,
                "no_warnings": True,
                "retries": 2,
                "fragment_retries": 2,
                "socket_timeout": 30,
                "progress_hooks": [progress_hook],
            }

            def download():
                with yt_dlp.YoutubeDL(options) as ydl:
                    return ydl.extract_info(url, download=True)

            await update_progress(status, "super_progress", 2, 100)
            info = await asyncio.to_thread(download)
            final_path = info.get("filepath")
            media_path = Path(final_path) if final_path and os.path.isfile(final_path) else None
            if media_path is None:
                files = [
                    Path(p) for p in glob.glob(os.path.join(temp_dir, "*"))
                    if os.path.isfile(p)
                    and not p.endswith((".part", ".ytdl", ".json", ".jpg", ".webp", ".png"))
                ]
                if len(files) == 1:
                    media_path = files[0]
                else:
                    raise RuntimeError(
                        "Could not verify one complete final media file; refusing to send a possibly incomplete stream."
                    )
            extension = media_path.suffix.lower()
            video_extensions = {".mp4", ".mkv", ".mov", ".webm", ".m4v", ".avi", ".flv", ".mpeg", ".mpg"}
            audio_extensions = {".mp3", ".m4a", ".aac", ".wav", ".flac", ".ogg", ".opus", ".wma"}
            is_video = info.get("vcodec") not in (None, "none") or extension in video_extensions
            is_audio = not is_video and (
                info.get("acodec") not in (None, "none") or extension in audio_extensions
            )
            promo = tr(user_id, "promo") if watermark_enabled else None
            await update_progress(status, "super_progress", 85, 100)

            last_archive_percent = {"value": -2}

            async def archive_progress(current, total, *_):
                percent = int(current * 12 / total) if total else 0
                if percent >= last_archive_percent["value"] + 2 or current >= total:
                    last_archive_percent["value"] = percent
                    await update_progress(status, "super_progress", 85 + percent, 100)

            if is_video:
                media_path = await make_iphone_compatible_video(
                    media_path, Path(temp_dir) / "iphone_compatible_video.mp4"
                )
                archived = await user_client.send_video(
                    archive_chat_id,
                    str(media_path),
                    caption=None,
                    duration=int(round(info.get("duration") or 0)),
                    width=int(info.get("width") or 0),
                    height=int(info.get("height") or 0),
                    supports_streaming=True,
                    progress=archive_progress,
                )
            elif is_audio:
                await bot.send_audio(
                    chat_id=message.chat.id,
                    audio=FSInputFile(str(media_path)),
                    title=info.get("title") or media_path.stem,
                    duration=int(round(info.get("duration") or 0)),
                )
                archived = None
            else:
                archived = await user_client.send_document(
                    archive_chat_id,
                    str(media_path),
                    caption=None,
                    progress=archive_progress,
                )

            await update_progress(status, "super_progress", 97, 100)
            if archived is not None:
                await bot.copy_message(
                    chat_id=message.chat.id,
                    from_chat_id=archive_chat_id,
                    message_id=archived.id,
                    caption=promo,
                )
                if is_video:
                    remember_last_video_request(user_id, archived.id)
            await update_progress(status, "super_progress", 100, 100)
        await safe_delete_message(status)
        if archived is not None and is_video:
            await message.answer(tr(user_id, "menu_after_video"), reply_markup=main_menu_keyboard(user_id))
    except asyncio.CancelledError:
        try:
            await status.edit_text(tr(user_id, "cancelled"), reply_markup=None)
        except Exception:
            logger.debug("Could not update cancelled Super Download status.", exc_info=True)
    except Exception:
        error = traceback.format_exc()
        logger.error("Super Download failed for %s:\n%s", url, error)
        try:
            await safe_delete_message(status)
        except Exception:
            logger.debug("Could not remove failed Super Download progress message.", exc_info=True)
        await report_error_to_archive("Super Download", message, error, user_id)
    finally:
        chat_action_task.cancel()
        try:
            await chat_action_task
        except asyncio.CancelledError:
            pass
        if active_downloads.get(user_id) is task:
            active_downloads.pop(user_id, None)



async def get_last_video_for_menu(message: Message) -> int | None:
    user_id = message.from_user.id
    video_message_id = last_video_requests.get(user_id)
    if not video_message_id:
        return None
    return video_message_id


async def menu_song_search(message: Message) -> None:
    user_id = message.from_user.id
    video_message_id = await get_last_video_for_menu(message)
    if not video_message_id:
        return
    status = await message.answer(tr(user_id, "song_searching"))
    try:
        with tempfile.TemporaryDirectory(prefix="skachatqr_shazam_") as temp_dir:
            archived_video = await user_client.get_messages(archive_chat_id, video_message_id)
            video_path = await user_client.download_media(archived_video, file_name=f"{temp_dir}/")
            if not video_path or not Path(video_path).is_file():
                raise RuntimeError("Could not download archived video for song recognition.")
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            source_video = getattr(archived_video, "video", None)
            source_duration = float(getattr(source_video, "duration", 0) or 0)
            sample_offsets = [0.0]
            if source_duration > 24:
                sample_offsets.append(max(0.0, (source_duration - 12) / 2))
            if source_duration > 36:
                sample_offsets.append(max(0.0, source_duration - 12))
            sample_offsets = list(dict.fromkeys(round(value, 2) for value in sample_offsets))
            track = None
            async with Shazam() as shazam:
                for sample_index, offset in enumerate(sample_offsets, start=1):
                    audio_path = Path(temp_dir) / f"recognition_{sample_index}.mp3"
                    extract_cmd = [
                        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                        "-ss", str(offset), "-i", str(video_path),
                        "-vn", "-map", "0:a:0", "-t", "12",
                        "-ac", "1", "-ar", "44100",
                        "-codec:a", "libmp3lame", "-q:a", "3", str(audio_path),
                    ]
                    process = await asyncio.create_subprocess_exec(
                        *extract_cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                    )
                    _, extract_error = await process.communicate()
                    if process.returncode != 0 or not audio_path.is_file() or not audio_path.stat().st_size:
                        raise RuntimeError(
                            f"Could not extract Shazam sample at {offset:.2f}s: "
                            + extract_error.decode("utf-8", errors="replace")[-1500:]
                        )
                    recognition = await shazam.recognize(str(audio_path))
                    track = getattr(recognition, "track", None)
                    if track is None and isinstance(recognition, dict):
                        track = recognition.get("track")
                    if track:
                        break
            if not track:
                await status.edit_text(tr(user_id, "song_not_found"))
                return
            def track_field(name: str):
                return track.get(name) if isinstance(track, dict) else getattr(track, name, None)
            title = str(track_field("title") or "").strip()
            artist = str(track_field("subtitle") or "").strip()
            if not title:
                await status.edit_text(tr(user_id, "song_not_found"))
                return
            query = " ".join(part for part in (title, artist) if part)
            search_options = youtube_search_options(temp_dir, download=False)
            def search_tracks():
                with yt_dlp.YoutubeDL(search_options) as ydl:
                    return ydl.extract_info(f"ytsearch5:{query}", download=False)
            search_result = await asyncio.to_thread(search_tracks)
            entries = [
                entry for entry in (search_result.get("entries") or [])
                if entry and entry.get("id")
            ][:5]
            if not entries:
                await status.edit_text(tr(user_id, "song_not_found"))
                return
            pending_song_choices[(user_id, video_message_id)] = [
                {"id": str(entry["id"]), "title": str(entry.get("title") or title), "artist": artist}
                for entry in entries
            ]
            buttons = [
                [InlineKeyboardButton(
                    text=f"{index + 1}. {(entry.get('title') or title)[:48]}",
                    callback_data=f"song_pick:{video_message_id}:{index}",
                )]
                for index, entry in enumerate(entries)
            ]
            await status.edit_text(
                tr(user_id, "song_results").format(title=title, artist=artist or "—"),
                reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
            )
    except Exception:
        error = traceback.format_exc()
        logger.error("Shazam menu recognition/search failed:\n%s", error)
        try:
            await safe_delete_message(status)
        except Exception:
            pass
        await report_error_to_archive("Audio izlew / Shazam", message, error, user_id)


async def menu_audio_download(message: Message) -> None:
    user_id = message.from_user.id
    video_message_id = await get_last_video_for_menu(message)
    if not video_message_id:
        return
    status = await message.answer(tr(user_id, "audio_progress"))
    try:
        with tempfile.TemporaryDirectory(prefix="skachatqr_audio_") as temp_dir:
            archived_video = await user_client.get_messages(archive_chat_id, video_message_id)
            video_path = await user_client.download_media(archived_video, file_name=f"{temp_dir}/")
            if not video_path or not Path(video_path).is_file():
                raise RuntimeError("Archived video could not be downloaded for audio extraction.")
            audio_path = Path(temp_dir) / "audio_SkachatQr_bot.mp3"
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            audio_cmd = [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(video_path), "-vn", "-map", "0:a:0",
                "-codec:a", "libmp3lame", "-q:a", "2", str(audio_path),
            ]
            process = await asyncio.create_subprocess_exec(
                *audio_cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            _, audio_error = await process.communicate()
            if process.returncode != 0 or not audio_path.is_file() or not audio_path.stat().st_size:
                raise RuntimeError("Audio extraction failed: " + audio_error.decode("utf-8", errors="replace")[-1500:])
            await bot.send_document(
                chat_id=message.chat.id,
                document=FSInputFile(str(audio_path), filename="audio_SkachatQr_bot.mp3"),
                caption=tr(user_id, "audio_caption"),
            )
        await safe_delete_message(status)
    except Exception:
        error = traceback.format_exc()
        logger.error("Audio menu download failed:\n%s", error)
        try:
            await safe_delete_message(status)
        except Exception:
            pass
        await report_error_to_archive("Audio skachat", message, error, user_id)


async def menu_video_note(message: Message) -> None:
    user_id = message.from_user.id
    video_message_id = await get_last_video_for_menu(message)
    if not video_message_id:
        return
    status = await message.answer(tr(user_id, "video_note_working"))
    try:
        with tempfile.TemporaryDirectory(prefix="skachatqr_video_note_") as temp_dir:
            archived_video = await user_client.get_messages(archive_chat_id, video_message_id)
            video_path = await user_client.download_media(archived_video, file_name=f"{temp_dir}/")
            if not video_path or not Path(video_path).is_file():
                raise RuntimeError("Archived video could not be downloaded for video-note conversion.")
            note_path = Path(temp_dir) / "video_note.mp4"
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            video_meta = getattr(archived_video, "video", None)
            source_duration = float(getattr(video_meta, "duration", 0) or 60)
            if source_duration > 60:
                await message.answer(tr(user_id, "video_note_too_long"))
            note_duration = min(source_duration, 60.0)
            note_cmd = [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(video_path),
                "-vf", "scale=480:480:force_original_aspect_ratio=increase,crop=480:480",
                "-t", "60", "-r", "30", "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                "-movflags", "+faststart", str(note_path),
            ]
            await run_ffmpeg_with_progress(note_cmd, status, note_duration, user_id)
            if not note_path.is_file() or not note_path.stat().st_size:
                raise RuntimeError("Video-note conversion produced no output file.")
            await bot.send_video_note(chat_id=message.chat.id, video_note=FSInputFile(str(note_path)))
        await safe_edit_message(
            status,
            tr(user_id, "video_note_complete").format(
                bar=progress_bar(100), total=format_clock(note_duration)
            ),
        )
        await asyncio.sleep(1)
        await safe_delete_message(status)
    except Exception:
        error = traceback.format_exc()
        logger.error("Video-note menu action failed:\n%s", error)
        try:
            await safe_delete_message(status)
        except Exception:
            pass
        await report_error_to_archive("Video xabar tayarlaw", message, error, user_id)
    finally:
        active_menu_actions.pop(user_id, None)


@dp.message(lambda message: bool(message.text) and message.text in MENU_BUTTON_TEXTS)
async def main_menu_button_handler(message: Message):
    user_id = message.from_user.id
    text = (message.text or "").strip()
    if text == tr(user_id, "menu_main"):
        display_name = message.from_user.full_name
        await message.answer(
            tr(user_id, "welcome").format(name=display_name)
            + ("\n\n📢 " + tr(user_id, "promo") if watermark_enabled else ""),
            reply_markup=ReplyKeyboardRemove(),
        )
    elif text in {
        tr(user_id, "menu_song"),
        tr(user_id, "menu_video_note"),
        tr(user_id, "menu_audio_download"),
    }:
        if user_id in active_menu_actions or user_id in active_downloads:
            return
        active_menu_actions[user_id] = text
        try:
            if text == tr(user_id, "menu_song"):
                await menu_song_search(message)
            elif text == tr(user_id, "menu_video_note"):
                await menu_video_note(message)
            else:
                await menu_audio_download(message)
        finally:
            active_menu_actions.pop(user_id, None)


@dp.message(F.text)
async def link_handler(message: Message):
    user_id = message.from_user.id
    running_task = active_downloads.get(user_id)
    if running_task and not running_task.done():
        return

    platform_match = PLATFORM_URL_RE.search(message.text or "")
    if platform_match:
        await handle_platform_link(message, platform_match.group(0).rstrip(".,)"))
        return

    parsed = parse_post_link(message.text)
    if not parsed:
        url_match = re.search(r"https?://[^\s]+", message.text or "", re.IGNORECASE)
        if url_match:
            await handle_super_download_link(message, url_match.group(0).rstrip(".,);]"))
            return
        return

    # Only Telegram work is changed. Other platform/menu handlers stay intact.
    if not archive_chat_id:
        logger.error("Telegram archive channel is unavailable.")
        await message.answer(tr(user_id, "no_media"))
        return

    source_chat_id, source_message_id = parsed
    current_task = asyncio.current_task()
    active_downloads[user_id] = current_task
    status = None
    chat_action_task = None

    try:
        status = await message.answer(tr(user_id, "checking"), reply_markup=cancel_keyboard(user_id))
        chat_action_task = asyncio.create_task(keep_chat_action(message.chat.id, ChatAction.UPLOAD_VIDEO))
        source_chat = await user_client.get_chat(source_chat_id)

        # Do not redistribute content that the channel or message protects.
        if getattr(source_chat, "has_protected_content", False):
            await status.edit_text(tr(user_id, "no_media"), reply_markup=None)
            return

        # A personal session must not expose private posts to unrelated users.
        # Only confirmable members may request a private post in their bot DM.
        if not getattr(source_chat, "username", None):
            if getattr(message.chat.type, "value", message.chat.type) != "private":
                await status.edit_text(tr(user_id, "not_yours"), reply_markup=None)
                return
            try:
                member = await user_client.get_chat_member(source_chat_id, user_id)
                member_status = getattr(member.status, "value", member.status)
                allowed = member_status in {"owner", "creator", "administrator", "member"}
                if member_status == "restricted":
                    allowed = bool(getattr(member, "is_member", False))
            except Exception:
                allowed = False
            if not allowed:
                await status.edit_text(tr(user_id, "not_yours"), reply_markup=None)
                return

        source_message = await user_client.get_messages(source_chat_id, source_message_id)
        if not source_message or not source_message.media or getattr(source_message, "has_protected_content", False):
            await status.edit_text(tr(user_id, "no_media"), reply_markup=None)
            return

        video_media = source_message.video
        if not video_media and source_message.document:
            mime = (source_message.document.mime_type or "").lower()
            filename = (source_message.document.file_name or "").lower()
            if mime.startswith("video/") or filename.endswith(
                (".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".mpeg", ".mpg")
            ):
                video_media = source_message.document

        video_duration = int(round(getattr(video_media, "duration", 0) or 0)) if video_media else 0
        video_width = int(getattr(video_media, "width", 0) or 0) if video_media else 0
        video_height = int(getattr(video_media, "height", 0) or 0) if video_media else 0
        progress_label = "video" if video_media else "file"
        last_percent = -1
        last_edit = 0.0
        loop = asyncio.get_running_loop()

        async def telegram_progress(percent, *, force=False):
            nonlocal last_percent, last_edit
            percent = max(0, min(100, int(percent)))
            now = loop.time()
            if percent <= last_percent:
                return
            if not force and (percent - last_percent < 2 or now - last_edit < 2):
                return
            try:
                await status.edit_text(
                    f"{tr(user_id, progress_label)}\n{progress_bar(percent)} {percent}%",
                    reply_markup=cancel_keyboard(user_id),
                )
                last_percent, last_edit = percent, now
            except TelegramRetryAfter:
                last_edit = now
            except Exception:
                logger.debug("Telegram progress edit skipped.", exc_info=True)

        async def download_progress(current, total, *_):
            if total:
                await telegram_progress(80 * current / total)

        async def archive_progress(current, total, *_):
            if total:
                await telegram_progress(85 + 12 * current / total)

        await telegram_progress(0, force=True)
        with tempfile.TemporaryDirectory(prefix="skachatqr_telegram_") as temp_dir:
            downloaded = await user_client.download_media(
                source_message,
                file_name=f"{temp_dir}/",
                progress=download_progress,
            )
            if not downloaded or not Path(downloaded).is_file():
                raise RuntimeError("Telegram media download failed.")
            media_path = Path(downloaded)
            if media_path.stat().st_size <= 0:
                raise RuntimeError("Telegram media is empty.")

            # Preserve the original file: no bot watermark, caption or FFmpeg conversion.
            await telegram_progress(85, force=True)
            if video_media and (source_message.video or media_path.suffix.lower() in {".mp4", ".m4v", ".mov"}):
                archived = await user_client.send_video(
                    archive_chat_id,
                    str(media_path),
                    caption=None,
                    duration=video_duration,
                    width=video_width,
                    height=video_height,
                    supports_streaming=media_path.suffix.lower() in {".mp4", ".m4v"},
                    progress=archive_progress,
                )
            else:
                # Keep non-streamable containers, e.g. MKV, as original files.
                archived = await user_client.send_document(
                    archive_chat_id, str(media_path), caption=None, progress=archive_progress
                )
            if not archived or not getattr(archived, "id", None):
                raise RuntimeError("Telegram archive upload failed.")

            await telegram_progress(97, force=True)
            await bot.copy_message(
                chat_id=message.chat.id,
                from_chat_id=archive_chat_id,
                message_id=archived.id,
            )
            await telegram_progress(100, force=True)
            if video_media:
                remember_last_video_request(user_id, archived.id)

        try:
            await safe_delete_message(status)
        except Exception:
            logger.debug("Telegram progress cleanup failed.", exc_info=True)
        if video_media:
            await message.answer(tr(user_id, "menu_after_video"), reply_markup=main_menu_keyboard(user_id))

    except asyncio.CancelledError:
        if status:
            try:
                await status.edit_text(tr(user_id, "cancelled"), reply_markup=None)
            except Exception:
                logger.debug("Could not update cancelled download status.", exc_info=True)
        raise
    except Exception:
        error = traceback.format_exc()
        logger.error("Telegram media download failed:\n%s", error)
        if status:
            try:
                await status.edit_text(tr(user_id, "no_media"), reply_markup=None)
            except Exception:
                logger.debug("Telegram error status update failed.", exc_info=True)
        # Keep a traceback only in server logs, not in the user's chat.
    finally:
        if chat_action_task:
            chat_action_task.cancel()
            try:
                await chat_action_task
            except asyncio.CancelledError:
                pass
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


async def send_loading_sticker(message: Message):
    """Temporarily show the bot logo as a Telegram sticker during media downloads."""
    logo_b64 = Path(__file__).parent / "assets" / "skachatqr_logo.png.b64"
    if not logo_b64.is_file():
        return None
    try:
        with tempfile.TemporaryDirectory(prefix="skachatqr_loading_sticker_") as temp_dir:
            png_path = Path(temp_dir) / "loading.png"
            webp_path = Path(temp_dir) / "loading.webp"
            png_path.write_bytes(base64.b64decode(logo_b64.read_text(encoding="ascii").strip()))
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            process = await asyncio.create_subprocess_exec(
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(png_path),
                "-vf", "scale=512:512:force_original_aspect_ratio=decrease,pad=512:512:(ow-iw)/2:(oh-ih)/2:color=0x00000000,format=rgba",
                "-frames:v", "1", "-c:v", "libwebp", "-lossless", "1", "-q:v", "80",
                str(webp_path),
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            _, error = await process.communicate()
            if process.returncode != 0 or not webp_path.is_file() or not webp_path.stat().st_size:
                raise RuntimeError(error.decode("utf-8", errors="replace")[-1000:])
            return await bot.send_sticker(
                chat_id=message.chat.id,
                sticker=FSInputFile(str(webp_path)),
            )
    except Exception:
        logger.debug("Loading sticker could not be sent; continuing without it.", exc_info=True)
        return None


def ensure_pot_provider() -> None:
    """Install and compile the cookies-free bgutil PO Token script provider."""
    repo_dir = Path(__file__).parent / "bgutil-ytdlp-pot-provider"
    server_dir = repo_dir / "server"
    built_entry = server_dir / "build" / "main.js"
    if built_entry.is_file():
        logger.info("bgutil PO Token script provider is already built.")
        return
    if not (repo_dir / ".git").exists():
        subprocess.run(
            ["git", "clone", "--depth", "1", "--branch", "2.0.2",
             "https://github.com/Brainicism/bgutil-ytdlp-pot-provider.git", str(repo_dir)],
            check=True, timeout=240,
        )
    subprocess.run(["npm", "ci"], cwd=server_dir, check=True, timeout=600)
    subprocess.run(["npx", "tsc"], cwd=server_dir, check=True, timeout=240)
    if not built_entry.is_file():
        raise RuntimeError("bgutil PO Token provider build/main.js tabılmadı.")
    logger.info("bgutil PO Token script provider installed and compiled.")


async def main():
    global user_client, archive_chat_id

    try:
        await asyncio.to_thread(ensure_pot_provider)
    except Exception:
        logger.exception("Cookies-free YouTube PO Token provider could not be prepared; YouTube downloads may fail.")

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
        archive_chat_id = await resolve_archive_channel()
        logger.info("Private archive channel resolved: %s", archive_chat_id)

        # Show /admin only in the administrator's Telegram command menu.
        await bot.set_my_commands(
            [BotCommand(command="start", description="Botty baslaw"), BotCommand(command="language", description="Til / Язык"), BotCommand(command="goal", description="Trading candle analysis"), BotCommand(command="search", description="Internetten izlew")],
            scope=BotCommandScopeDefault(),
        )
        if ADMIN_ID:
            await bot.set_my_commands(
                [
                    BotCommand(command="start", description="Botty baslaw"),
                    BotCommand(command="language", description="Til / Язык"),
                    BotCommand(command="goal", description="Trading candle analysis"),
                    BotCommand(command="search", description="Internetten izlew"),
                    BotCommand(command="signalstats", description="XAUUSD signal results"),
                    BotCommand(command="debug", description="Bot diagnostikasi"),
                    BotCommand(command="admin", description="Admin panel"),
                ],
                scope=BotCommandScopeChat(chat_id=ADMIN_ID),
            )

        # Confirm the bot can read/copy posts from the private archive channel.
        me = await bot.get_me()
        member = await bot.get_chat_member(archive_chat_id, me.id)
        if member.status not in {"administrator", "creator"}:
            raise RuntimeError("Bot arxiv kanalda admin emes. Botqa admin huqıqın beriń.")
        signal_task = asyncio.create_task(xauusd_signal_watcher(), name="xauusd-m5-signal-watcher")
        try:
            await dp.start_polling(bot)
        finally:
            signal_task.cancel()
            await asyncio.gather(signal_task, return_exceptions=True)
    finally:
        if user_client.is_connected:
            await user_client.stop()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())