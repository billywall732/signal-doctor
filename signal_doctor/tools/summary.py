"""make_summary: the "copy and text it to Billy" card, from templates (no LLM), in the user's language + English."""

from signal_doctor.i18n import t
from signal_doctor.tools.pii import scrub_pii

MAX_CHARS = 600


def _render(state: dict, playbook: dict | None, lang: str) -> str:
    ctx = state.get("context") or {}
    steps = {s["id"]: s for s in (playbook or {}).get("steps", [])}
    problem = (playbook or {}).get("title", {}).get(lang) or state.get("playbook_id") or state.get("area") or "?"

    lines = [t("summary_header", lang), t("summary_problem", lang, problem=problem)]
    device = ctx.get("device_type") or ctx.get("device_os")
    if device:
        lines.append(t("summary_device", lang, device=device))
    company = ctx.get("provider_isp") or ctx.get("carrier")
    if company:
        lines.append(t("summary_company", lang, company=company))

    if ctx.get("cell_works") is not None:
        lines.append(t("summary_cell_works" if ctx["cell_works"] else "summary_cell_down", lang))

    tried = []
    for h in state.get("history", []):
        # Steps may carry a short `label: {en, es}`; fall back to the step id.
        label = steps.get(h["step_id"], {}).get("label", {}).get(lang) or h["step_id"]
        tried.append(f"{label} ({t('result_' + h['result'], lang)})")
    if tried:
        lines.append(t("summary_tried", lang, tried="; ".join(tried)))

    checks = state.get("checks") or {}
    speed = checks.get("speed") or {}
    if speed.get("mbps") is not None:
        lines.append(t("summary_speed", lang, mbps=f"{speed['mbps']:g}", verdict=t("speed_" + speed["verdict"], lang)))
    lights = checks.get("lights") or {}
    if lights:
        lines.append(t("summary_lights", lang, which=lights.get("which", "?"), color=lights.get("color", "?"),
                       pattern=lights.get("pattern", "?")))
    lines.append(t("summary_status", lang))

    text, _ = scrub_pii("\n".join(lines))
    return text if len(text) <= MAX_CHARS else text[: MAX_CHARS - 1] + "…"


def make_summary(state: dict, playbook: dict | None = None) -> dict:
    """Return {"user_lang_text", "english_text"}, each at most 600 chars and scrubbed of PII."""
    return {
        "user_lang_text": _render(state, playbook, state.get("lang", "en")),
        "english_text": _render(state, playbook, "en"),
    }
