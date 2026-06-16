from __future__ import annotations

import re
import tempfile
from pathlib import Path

from aiogram import Bot
from aiogram.types import Message, MessageOrigin, PhotoSize, User


def message_text(message: Message) -> str:
    return message.text or message.caption or ""


def contains_bot_mention(text: str | None, bot_username: str) -> bool:
    if not text:
        return False
    escaped_username = re.escape(bot_username.removeprefix("@"))
    pattern = rf"(?<![A-Za-z0-9_])@{escaped_username}(?![A-Za-z0-9_])"
    return re.search(pattern, text, flags=re.IGNORECASE) is not None


def message_has_bot_mention(message: Message, bot_username: str) -> bool:
    text = message_text(message)
    if contains_bot_mention(text, bot_username):
        return True

    entities = message.entities if message.text is not None else message.caption_entities
    for entity in entities or []:
        if entity.type != "mention":
            continue
        mention = text[entity.offset : entity.offset + entity.length]
        if mention.casefold() == f"@{bot_username.removeprefix('@')}".casefold():
            return True
    return False


def display_name(user: User | None) -> str:
    if user is None:
        return "неизвестный пользователь"
    if user.full_name.strip():
        return user.full_name.strip()
    if user.username:
        return f"@{user.username}"
    return "неизвестный пользователь"


def origin_display_name(origin: MessageOrigin | None) -> str:
    if origin is None:
        return "неизвестный пользователь"
    if hasattr(origin, "sender_user"):
        return display_name(origin.sender_user)
    if hasattr(origin, "sender_user_name"):
        return origin.sender_user_name
    if hasattr(origin, "author_signature") and origin.author_signature:
        return origin.author_signature
    if hasattr(origin, "sender_chat"):
        return origin.sender_chat.title or "чат"
    if hasattr(origin, "chat"):
        return origin.chat.title or "канал"
    return "неизвестный пользователь"


def original_message_type(message: Message) -> str:
    if message.photo:
        return "photo"
    if message.text:
        return "text"
    return "unsupported"


def extract_original_text(message: Message, max_length: int) -> str:
    return (message.text or message.caption or "")[:max_length]


async def download_largest_photo(bot: Bot, message: Message) -> Path:
    if not message.photo:
        raise ValueError("Message does not contain a photo")
    return await download_photo_by_file_id(bot, message.photo[-1].file_id)


async def download_largest_photo_size(bot: Bot, photos: list[PhotoSize]) -> Path:
    if not photos:
        raise ValueError("Photo list is empty")
    return await download_photo_by_file_id(bot, photos[-1].file_id)


async def download_photo_by_file_id(bot: Bot, file_id: str) -> Path:
    with tempfile.NamedTemporaryFile(prefix="telegram-photo-", suffix=".jpg", delete=False) as file:
        path = Path(file.name)

    try:
        await bot.download(file_id, destination=path)
    except Exception:
        safe_unlink(path)
        raise
    return path


def safe_unlink(path: Path | None) -> None:
    if path is None:
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        # Cleanup failure is non-fatal; the OS will eventually clear /tmp.
        pass
