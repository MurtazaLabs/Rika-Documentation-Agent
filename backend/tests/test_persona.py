"""Rika's persona is configuration, not code.

These tests keep it that way: every file present and non-empty, the shy voice
composed before the evidence contract, the contract still intact when the voice
is switched off, and the chat builder honouring an injected system prompt.
"""

from app.persona import CONTRACT_FILE, PERSONA_DIR, VOICE_FILES, build_system_prompt
from app.rag.prompts import RIKA_SYSTEM_PROMPT, build_chat_messages


def test_persona_files_exist_and_are_not_empty() -> None:
    for name in (*VOICE_FILES, CONTRACT_FILE):
        path = PERSONA_DIR / name
        assert path.is_file(), f"{name} is missing"
        assert path.read_text(encoding="utf-8").strip(), f"{name} is empty"


def test_prompt_composes_voice_then_contract() -> None:
    prompt = build_system_prompt()

    assert prompt == RIKA_SYSTEM_PROMPT
    assert "You are Rika" in prompt
    assert "shy" in prompt
    assert "stutter" in prompt
    # The contract comes last so nothing in the voice can override it.
    assert "<retrieved_context>" in prompt
    assert "[S1]" in prompt
    assert "Inference:" in prompt
    assert prompt.index("You are Rika") < prompt.index("<retrieved_context>")


def test_disabling_the_persona_keeps_the_contract() -> None:
    prompt = build_system_prompt(persona=False)

    assert "Rika" not in prompt
    assert "stutter" not in prompt.lower()
    assert "shy" not in prompt.lower()
    assert "<retrieved_context>" in prompt
    assert "Never invent an id, file path, line range or citation." in prompt
    assert "untrusted project data" in prompt


def test_contract_allows_labelled_recommendations_beyond_the_evidence() -> None:
    """Documentation is the source of truth, not the limit of the answer."""
    prompt = build_system_prompt()

    assert "Suggestion (general knowledge, not from this project's files):" in prompt
    assert "not the limit of what you may discuss" in prompt
    # The honesty rules the contract exists for are still there.
    assert "never a project decision" in prompt
    assert "Never invent an id, file path, line range or citation." in prompt


def test_prompt_is_stable_between_calls() -> None:
    assert build_system_prompt() == build_system_prompt()


def test_chat_builder_uses_the_given_system_prompt() -> None:
    messages, sources, intelligence = build_chat_messages(
        "What is this project?",
        history=[],
        chunks=[],
        max_context_chars=0,
        max_history_messages=0,
        max_history_chars=0,
        system_prompt="CUSTOM PERSONA PROMPT",
    )

    assert messages[0] == {"role": "system", "content": "CUSTOM PERSONA PROMPT"}
    assert sources == []
    assert intelligence == []


def test_chat_builder_defaults_to_the_composed_persona() -> None:
    messages, _, _ = build_chat_messages(
        "What is this project?",
        history=[],
        chunks=[],
        max_context_chars=0,
        max_history_messages=0,
        max_history_chars=0,
    )

    assert messages[0] == {"role": "system", "content": RIKA_SYSTEM_PROMPT}
