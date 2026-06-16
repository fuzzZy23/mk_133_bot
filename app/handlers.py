from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path

from aiogram import Bot, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message

from app.config import Settings
from app.gemini_client import (
    LOCATION_UNSUPPORTED_REASON,
    CommentContext,
    GeminiClient,
    GeminiError,
)
from app.prompt_loader import load_prompts
from app.telegram_utils import (
    display_name,
    download_largest_photo,
    download_largest_photo_size,
    extract_original_text,
    message_has_bot_mention,
    message_text,
    origin_display_name,
    original_message_type,
    safe_unlink,
)


logger = logging.getLogger(__name__)

REPLY_REQUIRED_TEXT = "Ответь на сообщение реплаем и позови меня через @{username}."
REPLY_NOT_AVAILABLE_TEXT = (
    "Вижу вызов, но Telegram не передал мне исходное сообщение. "
    "Отключи Privacy Mode у бота через BotFather и попробуй ещё раз на новом сообщении."
)
UNSUPPORTED_TEXT = "Пока умею комментировать только текст и картинки."
PHOTO_DOWNLOAD_ERROR_TEXT = (
    "Не смог скачать картинку, Telegram опять решил пожить своей жизнью."
)
GEMINI_ERROR_TEXT = "Gemini задумался о смысле жизни и не вернулся. Попробуй ещё раз."
GEMINI_LOCATION_UNSUPPORTED_TEXT = (
    "Gemini API недоступен из текущего региона. "
    "Бот всё понял, но Google решил поставить шлагбаум."
)
TELEGRAM_ERROR_TEXT = "Telegram что-то сломал по дороге. Попробуй ещё раз."


async def _safe_reply(message: Message, text: str) -> bool:
    try:
        await message.reply(text)
        return True
    except TelegramAPIError:
        logger.exception("Telegram API error while replying in chat_id=%s", message.chat.id)
        return False


@dataclass(frozen=True, slots=True)
class OriginalTarget:
    source_type: str
    author_name: str
    text: str
    source: str
    message: Message | None = None


EXTERNAL_UNSUPPORTED_FIELDS = (
    "animation",
    "audio",
    "document",
    "live_photo",
    "paid_media",
    "sticker",
    "story",
    "video",
    "video_note",
    "voice",
    "checklist",
    "contact",
    "dice",
    "game",
    "giveaway",
    "giveaway_winners",
    "invoice",
    "location",
    "poll",
    "venue",
)


def _reply_fields_snapshot(message: Message) -> str:
    external = message.external_reply
    return (
        f"reply_to_message={message.reply_to_message is not None} "
        f"external_reply={external is not None} "
        f"quote={message.quote is not None} "
        f"external_photo={bool(external and external.photo)} "
        f"external_message_id={getattr(external, 'message_id', None)} "
        f"external_chat_id={getattr(getattr(external, 'chat', None), 'id', None)}"
    )


def _resolve_original_target(message: Message, max_text_length: int) -> OriginalTarget | None:
    original = message.reply_to_message
    if original is not None:
        return OriginalTarget(
            source_type=original_message_type(original),
            author_name=display_name(original.from_user),
            text=extract_original_text(original, max_text_length),
            source="reply_to_message",
            message=original,
        )

    external = message.external_reply
    quote_text = (message.quote.text if message.quote else "")[:max_text_length]
    if external is None:
        if quote_text:
            return OriginalTarget(
                source_type="text",
                author_name="неизвестный пользователь",
                text=quote_text,
                source="quote",
            )
        return None

    if external.photo:
        return OriginalTarget(
            source_type="photo",
            author_name=origin_display_name(external.origin),
            text=quote_text,
            source="external_reply",
        )
    if quote_text:
        return OriginalTarget(
            source_type="text",
            author_name=origin_display_name(external.origin),
            text=quote_text,
            source="external_reply",
        )
    if any(getattr(external, field) for field in EXTERNAL_UNSUPPORTED_FIELDS):
        return OriginalTarget(
            source_type="unsupported",
            author_name=origin_display_name(external.origin),
            text="",
            source="external_reply",
        )
    return None


def build_router(settings: Settings, gemini: GeminiClient) -> Router:
    router = Router(name="comment-handler")

    @router.message()
    async def handle_message(message: Message, bot: Bot) -> None:
        if message.chat.type not in {ChatType.GROUP, ChatType.SUPERGROUP}:
            logger.debug(
                "Ignoring message_id=%s because chat_type=%s",
                message.message_id,
                message.chat.type,
            )
            return
        if message.from_user and message.from_user.id == bot.id:
            logger.debug("Ignoring own message_id=%s", message.message_id)
            return

        caller_text = message_text(message)
        if not message_has_bot_mention(message, settings.bot_username):
            logger.debug(
                "Ignoring message_id=%s chat_id=%s: no mention of @%s; "
                "text_present=%s entities=%s caption_entities=%s",
                message.message_id,
                message.chat.id,
                settings.bot_username,
                bool(caller_text),
                bool(message.entities),
                bool(message.caption_entities),
            )
            return
        if settings.allowed_chat_ids and message.chat.id not in settings.allowed_chat_ids:
            logger.info(
                "Ignoring invocation from disallowed chat_id=%s", message.chat.id
            )
            return

        logger.info("Bot invoked in chat_id=%s", message.chat.id)

        target = _resolve_original_target(message, settings.max_text_length)
        if target is None:
            logger.info(
                "Invocation in chat_id=%s has no available reply data: %s",
                message.chat.id,
                _reply_fields_snapshot(message),
            )
            await _safe_reply(
                message,
                REPLY_NOT_AVAILABLE_TEXT
                if message.external_reply or message.quote
                else REPLY_REQUIRED_TEXT.format(username=settings.bot_username),
            )
            return

        if target.message is None and (message.external_reply or message.quote):
            logger.info(
                "Using fallback reply data in chat_id=%s: source=%s %s",
                message.chat.id,
                target.source,
                _reply_fields_snapshot(message),
            )

        source_type = target.source_type
        logger.info(
            "Original message type=%s chat_id=%s", source_type, message.chat.id
        )
        if source_type == "unsupported":
            await _safe_reply(message, UNSUPPORTED_TEXT)
            return

        image_path: Path | None = None
        if source_type == "photo":
            try:
                if target.message is not None:
                    image_path = await download_largest_photo(bot, target.message)
                elif message.external_reply and message.external_reply.photo:
                    image_path = await download_largest_photo_size(
                        bot, message.external_reply.photo
                    )
            except Exception:
                logger.exception("Photo download failed in chat_id=%s", message.chat.id)
                await _safe_reply(message, PHOTO_DOWNLOAD_ERROR_TEXT)
                return

        try:
            prompts = load_prompts(settings.config_dir)
            context = CommentContext(
                chat_context=prompts.chat_context,
                caller_name=display_name(message.from_user),
                original_author_name=target.author_name,
                caller_message_text=caller_text[: settings.max_text_length],
                original_message_text=target.text,
            )
            logger.info("Calling Gemini for chat_id=%s", message.chat.id)
            comment = await gemini.generate_comment(
                system_prompt=prompts.system_prompt,
                context=context,
                image_path=image_path,
            )
            if not await _safe_reply(message, comment):
                await _safe_reply(message, TELEGRAM_ERROR_TEXT)
        except GeminiError as exc:
            if exc.reason == LOCATION_UNSUPPORTED_REASON:
                logger.error(
                    "Gemini API location is unsupported for chat_id=%s",
                    message.chat.id,
                )
                await _safe_reply(message, GEMINI_LOCATION_UNSUPPORTED_TEXT)
            else:
                logger.exception("Gemini API error in chat_id=%s", message.chat.id)
                await _safe_reply(message, GEMINI_ERROR_TEXT)
        except OSError:
            logger.exception("Could not read prompt files")
            await _safe_reply(message, GEMINI_ERROR_TEXT)
        finally:
            safe_unlink(image_path)

    return router
