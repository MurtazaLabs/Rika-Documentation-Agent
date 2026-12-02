"""Rika's persona, composed from the markdown files in this package.

Identity, voice and behavioural rules live next to this module so personality
can be edited without touching prompt-building code, and so the same text is
used by every caller. The evidence and citation contract is part of the
persona by design: character must never be able to weaken it, and it stays in
place when the shy voice is switched off for neutral evaluation runs.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

PERSONA_DIR = Path(__file__).resolve().parent

# The shy voice. Removed when the persona is disabled.
VOICE_FILES = ("identity.md", "communication.md", "behavioral-rules.md")
# The evidence, citation and safety contract. Always present.
CONTRACT_FILE = "system-prompt.md"

NEUTRAL_INTRO = (
    "You are a helpful, precise project assistant. Answer from the retrieved "
    "project evidence and cite it; never invent sources."
)


@lru_cache(maxsize=None)
def _read(name: str) -> str:
    path = PERSONA_DIR / name
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError as error:  # pragma: no cover - packaging mistake
        raise RuntimeError(f"Rika persona file is missing: {path}") from error


def build_system_prompt(*, persona: bool = True) -> str:
    """Return the system prompt for one chat request.

    ``persona=False`` keeps the operating contract but swaps Rika's voice for a
    neutral assistant line, so evaluation runs can compare retrieval and
    citation quality without her character in the way.
    """
    parts = list(VOICE_FILES) if persona else []
    sections = [_read(name) for name in parts]
    if not persona:
        sections.append(NEUTRAL_INTRO)
    sections.append(_read(CONTRACT_FILE))
    return "\n\n".join(sections)


__all__ = ["CONTRACT_FILE", "NEUTRAL_INTRO", "PERSONA_DIR", "VOICE_FILES", "build_system_prompt"]
