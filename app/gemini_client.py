from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from google import genai
from google.genai import errors, types


EMPTY_RESPONSE = "Даже я не смог придумать комментарий. Ситуация сильнее ИИ."
LOCATION_UNSUPPORTED_REASON = "location_unsupported"


class GeminiError(RuntimeError):
    """A safe application-level wrapper for Gemini SDK failures."""

    def __init__(self, message: str, reason: str = "api_error") -> None:
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class CommentContext:
    chat_context: str
    caller_name: str
    original_author_name: str
    caller_message_text: str
    original_message_text: str


def build_user_prompt(context: CommentContext) -> str:
    return (
        "[КОНТЕКСТ ЧАТА]\n"
        f"{context.chat_context}\n"
        "[КТО ВЫЗВАЛ БОТА]\n"
        f"{context.caller_name}\n"
        "[АВТОР ИСХОДНОГО СООБЩЕНИЯ]\n"
        f"{context.original_author_name}\n"
        "[ТЕКСТ ВЫЗОВА БОТА]\n"
        f"{context.caller_message_text}\n"
        "[ИСХОДНОЕ СООБЩЕНИЕ]\n"
        f"{context.original_message_text}\n"
        "Дай короткий язвительный комментарий к исходному сообщению или картинке."
    )


def normalize_response(text: str | None) -> str:
    normalized = (text or "").strip()
    if not normalized:
        return EMPTY_RESPONSE
    return normalized[:1000]


def gemini_error_reason(exc: BaseException) -> str:
    status = getattr(exc, "status", "")
    message = getattr(exc, "message", str(exc))
    if (
        status == "FAILED_PRECONDITION"
        and "User location is not supported" in message
    ):
        return LOCATION_UNSUPPORTED_REASON
    return "api_error"


class GeminiClient:
    def __init__(
        self,
        api_key: str,
        model: str,
        max_output_tokens: int,
        temperature: float,
    ) -> None:
        self._client = genai.Client(api_key=api_key)
        self._model = model
        self._max_output_tokens = max_output_tokens
        self._temperature = temperature

    async def generate_comment(
        self,
        system_prompt: str,
        context: CommentContext,
        image_path: Path | None = None,
    ) -> str:
        contents: list[str | types.Part] = [build_user_prompt(context)]
        if image_path is not None:
            contents.append(
                types.Part.from_bytes(
                    data=image_path.read_bytes(),
                    mime_type="image/jpeg",
                )
            )

        try:
            response = await self._client.aio.models.generate_content(
                model=self._model,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    max_output_tokens=self._max_output_tokens,
                    temperature=self._temperature,
                ),
            )
            return normalize_response(response.text)
        except errors.APIError as exc:
            raise GeminiError(
                "Gemini request failed", reason=gemini_error_reason(exc)
            ) from exc
        except Exception as exc:
            raise GeminiError("Gemini request failed") from exc

    async def close(self) -> None:
        await self._client.aio.aclose()
