import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from google.genai import errors

from app.gemini_client import (
    EMPTY_RESPONSE,
    LOCATION_UNSUPPORTED_REASON,
    CommentContext,
    GeminiClient,
    build_user_prompt,
    gemini_error_reason,
    normalize_response,
)
from app.prompt_loader import load_prompts
from app.telegram_utils import contains_bot_mention, message_has_bot_mention

from aiogram.types import Chat, Message, MessageEntity
from aiogram.enums import ChatType
from datetime import datetime, timezone


class MentionTests(unittest.TestCase):
    def test_finds_case_insensitive_exact_username(self) -> None:
        self.assertTrue(contains_bot_mention("эй, @My_Comment_Bot оцени", "my_comment_bot"))
        self.assertFalse(contains_bot_mention("@my_comment_bot_extra", "my_comment_bot"))
        self.assertFalse(contains_bot_mention("обычное сообщение", "my_comment_bot"))

    def test_finds_username_from_message_entities(self) -> None:
        message = Message(
            message_id=1,
            date=datetime.now(timezone.utc),
            chat=Chat(id=-100123, type=ChatType.SUPERGROUP, title="Test"),
            text="@comment_bot оцени",
            entities=[MessageEntity(type="mention", offset=0, length=12)],
        )

        self.assertTrue(message_has_bot_mention(message, "comment_bot"))


class PromptTests(unittest.TestCase):
    def test_prompts_are_read_fresh(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config_dir = Path(directory)
            prompt_path = config_dir / "prompt.txt"
            prompt_path.write_text("first", encoding="utf-8")
            self.assertEqual(load_prompts(config_dir).system_prompt, "first")

            prompt_path.write_text("second", encoding="utf-8")
            self.assertEqual(load_prompts(config_dir).system_prompt, "second")
            self.assertEqual(load_prompts(config_dir).chat_context, "")


class GeminiFormattingTests(unittest.TestCase):
    def test_builds_context_prompt(self) -> None:
        context = CommentContext("чат", "Илья", "Саша", "оцени", "начну бегать")
        prompt = build_user_prompt(context)
        self.assertIn("[КОНТЕКСТ ЧАТА]\nчат", prompt)
        self.assertIn("[ИСХОДНОЕ СООБЩЕНИЕ]\nначну бегать", prompt)

    def test_normalizes_empty_and_long_responses(self) -> None:
        self.assertEqual(normalize_response("   "), EMPTY_RESPONSE)
        self.assertEqual(len(normalize_response("x" * 1200)), 1000)

    def test_detects_unsupported_location_error(self) -> None:
        exc = errors.ClientError(
            400,
            {
                "error": {
                    "message": "User location is not supported for the API use.",
                    "status": "FAILED_PRECONDITION",
                }
            },
        )

        self.assertEqual(gemini_error_reason(exc), LOCATION_UNSUPPORTED_REASON)


class GeminiClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_sends_jpeg_as_multimodal_part(self) -> None:
        generate_content = AsyncMock(return_value=SimpleNamespace(text="  ответ  "))
        client = object.__new__(GeminiClient)
        client._client = SimpleNamespace(
            aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
        )
        client._model = "test-model"
        client._max_output_tokens = 300
        client._temperature = 0.9
        context = CommentContext("чат", "Илья", "Саша", "оцени", "")

        with tempfile.TemporaryDirectory() as directory:
            image_path = Path(directory) / "photo.jpg"
            image_path.write_bytes(b"jpeg-bytes")
            response = await client.generate_comment("system", context, image_path)

        self.assertEqual(response, "ответ")
        call = generate_content.await_args.kwargs
        self.assertEqual(call["model"], "test-model")
        image_part = call["contents"][1]
        self.assertEqual(image_part.inline_data.mime_type, "image/jpeg")
        self.assertEqual(image_part.inline_data.data, b"jpeg-bytes")


if __name__ == "__main__":
    unittest.main()
