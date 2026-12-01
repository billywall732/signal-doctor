"""safety_check: steps tagged risk: high must pass the safety gate before they're shown."""


def safety_check(step: dict) -> str:
    """Return "warn" for risk: high steps, else "ok"."""
    return "warn" if step.get("risk") == "high" else "ok"
