import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiogram.enums import ChatType
from aiogram.types import (
    Chat,
    ExternalReplyInfo,
    Message,
    MessageOriginUser,
    PhotoSize,
    User,
    Voice,
)

from app.config import Settings
from app.handlers import (
    REPLY_NOT_AVAILABLE_TEXT,
    REPLY_REQUIRED_TEXT,
    UNSUPPORTED_TEXT,
    build_router,
)


class HandlerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        config_dir = Path(self.temp_dir.name)
        (config_dir / "prompt.txt").write_text("system", encoding="utf-8")
        (config_dir / "chat_context.txt").write_text("context", encoding="utf-8")
        self.settings = Settings(
            telegram_bot_token="token",
            gemini_api_key="key",
            bot_username="comment_bot",
            config_dir=config_dir,
            _env_file=None,
        )
        self.gemini = SimpleNamespace(generate_comment=AsyncMock(return_value="шутка"))
        self.callback = build_router(self.settings, self.gemini).message.handlers[0].callback
        self.bot = SimpleNamespace(id=999)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    @staticmethod
    def make_message(text: str, reply: Message | None = None) -> Message:
        return Message(
            message_id=2,
            date=datetime.now(timezone.utc),
            chat=Chat(id=-100123, type=ChatType.SUPERGROUP, title="Test"),
            from_user=User(id=10, is_bot=False, first_name="Caller"),
            text=text,
            reply_to_message=reply,
        )

    @staticmethod
    def make_original_text() -> Message:
        return Message(
            message_id=1,
            date=datetime.now(timezone.utc),
            chat=Chat(id=-100123, type=ChatType.SUPERGROUP, title="Test"),
            from_user=User(id=11, is_bot=False, first_name="Author"),
            text="Я сегодня точно начну бегать.",
        )

    @staticmethod
    def make_original_voice() -> Message:
        return Message(
            message_id=1,
            date=datetime.now(timezone.utc),
            chat=Chat(id=-100123, type=ChatType.SUPERGROUP, title="Test"),
            from_user=User(id=11, is_bot=False, first_name="Author"),
            voice=Voice(file_id="voice", file_unique_id="unique", duration=1),
        )

    @staticmethod
    def make_external_photo_message(text: str) -> Message:
        now = datetime.now(timezone.utc)
        return Message(
            message_id=2,
            date=now,
            chat=Chat(id=-100123, type=ChatType.SUPERGROUP, title="Test"),
            from_user=User(id=10, is_bot=False, first_name="Caller"),
            text=text,
            external_reply=ExternalReplyInfo(
                origin=MessageOriginUser(
                    type="user",
                    date=now,
                    sender_user=User(id=11, is_bot=False, first_name="Author"),
                ),
                photo=[
                    PhotoSize(
                        file_id="small",
                        file_unique_id="small-unique",
                        width=100,
                        height=100,
                    ),
                    PhotoSize(
                        file_id="large",
                        file_unique_id="large-unique",
                        width=1000,
                        height=1000,
                    ),
                ],
            ),
        )

    @staticmethod
    def make_external_without_content_message(text: str) -> Message:
        now = datetime.now(timezone.utc)
        return Message(
            message_id=2,
            date=now,
            chat=Chat(id=-100123, type=ChatType.SUPERGROUP, title="Test"),
            from_user=User(id=10, is_bot=False, first_name="Caller"),
            text=text,
            external_reply=ExternalReplyInfo(
                origin=MessageOriginUser(
                    type="user",
                    date=now,
                    sender_user=User(id=11, is_bot=False, first_name="Author"),
                ),
            ),
        )

    async def test_ignores_message_without_mention(self) -> None:
        message = self.make_message("обычное сообщение", self.make_original_text())
        with patch("app.handlers._safe_reply", new=AsyncMock()) as safe_reply:
            await self.callback(message, self.bot)

        safe_reply.assert_not_awaited()
        self.gemini.generate_comment.assert_not_awaited()

    async def test_mention_without_reply_gets_hint(self) -> None:
        message = self.make_message("@comment_bot привет")
        with patch(
            "app.handlers._safe_reply", new=AsyncMock(return_value=True)
        ) as safe_reply:
            await self.callback(message, self.bot)

        safe_reply.assert_awaited_once_with(
            message, REPLY_REQUIRED_TEXT.format(username="comment_bot")
        )
        self.gemini.generate_comment.assert_not_awaited()

    async def test_reply_to_text_calls_gemini_and_replies(self) -> None:
        message = self.make_message("@comment_bot оцени", self.make_original_text())
        with patch(
            "app.handlers._safe_reply", new=AsyncMock(return_value=True)
        ) as safe_reply:
            await self.callback(message, self.bot)

        self.gemini.generate_comment.assert_awaited_once()
        call = self.gemini.generate_comment.await_args.kwargs
        self.assertEqual(call["system_prompt"], "system")
        self.assertEqual(call["context"].original_message_text, "Я сегодня точно начну бегать.")
        self.assertIsNone(call["image_path"])
        safe_reply.assert_awaited_once_with(message, "шутка")

    async def test_unsupported_reply_gets_clear_message(self) -> None:
        message = self.make_message("@comment_bot оцени", self.make_original_voice())
        with patch(
            "app.handlers._safe_reply", new=AsyncMock(return_value=True)
        ) as safe_reply:
            await self.callback(message, self.bot)

        safe_reply.assert_awaited_once_with(message, UNSUPPORTED_TEXT)
        self.gemini.generate_comment.assert_not_awaited()

    async def test_external_reply_photo_fallback_calls_gemini(self) -> None:
        message = self.make_external_photo_message("@comment_bot оцени")
        image_path = Path(self.temp_dir.name) / "photo.jpg"
        image_path.write_bytes(b"image")
        with (
            patch("app.handlers._safe_reply", new=AsyncMock(return_value=True)) as safe_reply,
            patch(
                "app.handlers.download_largest_photo_size",
                new=AsyncMock(return_value=image_path),
            ) as download_photo,
        ):
            await self.callback(message, self.bot)

        download_photo.assert_awaited_once()
        self.gemini.generate_comment.assert_awaited_once()
        call = self.gemini.generate_comment.await_args.kwargs
        self.assertEqual(call["context"].original_author_name, "Author")
        self.assertEqual(call["image_path"], image_path)
        safe_reply.assert_awaited_once_with(message, "шутка")

    async def test_external_reply_without_content_explains_privacy_mode(self) -> None:
        message = self.make_external_without_content_message("@comment_bot оцени")
        with patch(
            "app.handlers._safe_reply", new=AsyncMock(return_value=True)
        ) as safe_reply:
            await self.callback(message, self.bot)

        safe_reply.assert_awaited_once_with(message, REPLY_NOT_AVAILABLE_TEXT)
        self.gemini.generate_comment.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
