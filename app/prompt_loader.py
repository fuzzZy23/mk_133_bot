from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class PromptBundle:
    system_prompt: str
    chat_context: str


def load_prompts(config_dir: Path) -> PromptBundle:
    """Read prompts on every call so edits apply without a restart."""
    prompt_path = config_dir / "prompt.txt"
    context_path = config_dir / "chat_context.txt"

    system_prompt = prompt_path.read_text(encoding="utf-8").strip()
    chat_context = (
        context_path.read_text(encoding="utf-8").strip()
        if context_path.exists()
        else ""
    )
    return PromptBundle(system_prompt=system_prompt, chat_context=chat_context)
