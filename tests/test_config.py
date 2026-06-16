import os
import unittest
from unittest.mock import patch

from app.config import ConfigurationError, Settings


VALID_ENV = {
    "TELEGRAM_BOT_TOKEN": "telegram-token",
    "GEMINI_API_KEY": "gemini-key",
    "BOT_USERNAME": "@my_comment_bot",
}


class SettingsTests(unittest.TestCase):
    def test_normalizes_username_and_parses_allowed_chats(self) -> None:
        env = {**VALID_ENV, "ALLOWED_CHAT_IDS": "-1001, 42"}
        with patch.dict(os.environ, env, clear=True):
            settings = Settings(_env_file=None)

        self.assertEqual(settings.bot_username, "my_comment_bot")
        self.assertEqual(settings.allowed_chat_ids, frozenset({-1001, 42}))

    def test_missing_token_has_clear_error(self) -> None:
        env = {key: value for key, value in VALID_ENV.items() if key != "TELEGRAM_BOT_TOKEN"}
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaisesRegex(
                ConfigurationError,
                "Missing required environment variable: TELEGRAM_BOT_TOKEN",
            ):
                Settings(_env_file=None)


if __name__ == "__main__":
    unittest.main()
