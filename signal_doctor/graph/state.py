"""Conversation state. Lives only in memory (InMemorySaver) for one session; typed text is scrubbed first."""

from typing import Annotated, TypedDict


def log(old: list | None, new: list | None) -> list:
    """Append-only list that a node can clear by returning None."""
    return [] if new is None else (old or []) + new


class State(TypedDict, total=False):
    lang: str  # "en" | "es"
    area: str | None  # buttons.AREAS
    playbook_id: str | None
    context: dict  # slot -> button id (buttons.SLOTS)
    step_idx: int
    jump_to: str | None  # step id a playbook `on` target jumps to
    history: list  # [{step_id, result: fixed | not_fixed | skipped}]
    checks: dict  # near_box, scope_verdict, congestion: verdicts; speed / lights: dicts for the summary
    turns: int
    status: str  # active | resolved | provider | escalated | ended
    pending: dict  # what the next interrupt waits for: {kind, buttons, expects, ...}
    outbox: Annotated[list, log]  # messages since the last wait; cleared on every resume
    tools_called: Annotated[list, log]  # tool names only, for tests and the eval
    button: str | None  # last button id (consumed by the handler)
    text: str | None  # last typed text, already PII-scrubbed
    pii: list  # PII flags found in the last typed text
    llm_calls: int
    ack: dict  # rotation counters for acknowledgments / not_fixed / cant_do
    ack_next: bool  # start the next step with an acknowledgment
    gate_ok: str | None  # step id that passed the safety gate
    lights: dict  # lights picker answers so far
    tries: int  # unreadable speed numbers so far


def initial_state(lang: str = "en") -> State:
    return {
        "lang": "es" if lang == "es" else "en",
        "area": None,
        "playbook_id": None,
        "context": {},
        "step_idx": 0,
        "jump_to": None,
        "history": [],
        "checks": {},
        "turns": 0,
        "status": "active",
        "pending": {},
        "outbox": None,
        "tools_called": None,
        "button": None,
        "text": None,
        "pii": [],
        "llm_calls": 0,
        "ack": {},
        "ack_next": False,
        "gate_ok": None,
        "lights": {},
        "tries": 0,
    }
