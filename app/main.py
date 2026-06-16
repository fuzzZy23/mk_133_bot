from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramAPIError

from app.config import ConfigurationError, load_settings
from app.gemini_client import GeminiClient
from app.handlers import build_router
from app.logger import setup_logging


logger = logging.getLogger(__name__)


async def run() -> None:
    settings = load_settings()
    setup_logging(settings.log_level)

    bot = Bot(token=settings.telegram_bot_token)
    gemini = GeminiClient(
        api_key=settings.gemini_api_key,
        model=settings.gemini_model,
        max_output_tokens=settings.max_output_tokens,
        temperature=settings.temperature,
    )
    dispatcher = Dispatcher()
    dispatcher.include_router(build_router(settings, gemini))

    try:
        logger.info("Starting application")
        bot_info = await bot.get_me()
        logger.info("Starting bot @%s", bot_info.username)
        logger.info(
            "Telegram privacy disabled / can read all group messages: %s",
            bot_info.can_read_all_group_messages,
        )
        if bot_info.can_read_all_group_messages is not True:
            logger.warning(
                "Telegram still reports privacy mode as enabled. "
                "Disable Privacy Mode in BotFather, then remove and add the bot "
                "to the group again if this value does not change."
            )
        logger.info("Configured mention username @%s", settings.bot_username)
        if settings.allowed_chat_ids:
            logger.info("Allowed chat IDs: %s", sorted(settings.allowed_chat_ids))
        else:
            logger.info("Allowed chat IDs: all groups")
        if bot_info.username and bot_info.username.lower() != settings.bot_username.lower():
            logger.warning(
                "BOT_USERNAME=%s does not match Telegram username=%s",
                settings.bot_username,
                bot_info.username,
            )
        await dispatcher.start_polling(bot)
    finally:
        await gemini.close()
        await bot.session.close()


def main() -> None:
    try:
        asyncio.run(run())
    except ConfigurationError as exc:
        setup_logging()
        logger.error("%s", exc)
        raise SystemExit(1) from exc
    except TelegramAPIError as exc:
        logger.exception("Telegram API error during startup or polling")
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
