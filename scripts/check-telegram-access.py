from __future__ import annotations

import asyncio

from aiogram import Bot

from app.config import load_settings


async def main() -> None:
    settings = load_settings()
    bot = Bot(token=settings.telegram_bot_token)
    try:
        me = await bot.get_me()
        webhook = await bot.get_webhook_info()
        print(f"username: @{me.username}")
        print(f"id: {me.id}")
        print(f"can_read_all_group_messages: {me.can_read_all_group_messages}")
        print(f"webhook_url: {webhook.url or '<empty>'}")
        print(f"pending_update_count: {webhook.pending_update_count}")
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
