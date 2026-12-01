"""Load and validate the playbook YAML (the fixed decision tree). See docs/03-playbooks.md for the format."""

import re
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from signal_doctor import buttons

PLAYBOOK_DIR = Path(__file__).resolve().parents[1] / "data" / "playbooks"

HELPERS = ("near_box", "speed_check_guided", "lights")
TEXT_FIELDS = ("say", "label", "why", "warning")
DEVICE_KEYS = ("iphone", "android", "other")
TERMINALS = ("provider", "escalate", "resolved")

# Keys a condition (triage.when, only_if, on) may test, and their allowed values.
CHECK_VALUES = {
    "near_box": ("better", "same", "unknown"),
    "scope_verdict": ("single_device", "home_wifi", "home_equipment", "isp_outage_likely", "cell_network"),
    "congestion": ("likely", "unlikely"),
    "lights_next": ("check_power", "wait", "provider", "continue", "light_guide"),
    "speed": ("very_slow", "slow", "ok", "good", "unknown"),
}
CONDITION_VALUES = {**buttons.SLOTS, **CHECK_VALUES}
SLOT_FOR_PLACEHOLDER = {"device": "device_os", "isp": "provider_isp", "carrier": "carrier", "thing": "thing"}
LINKS = {f"{who}.{kind}" for who in ("isp", "carrier") for kind in ("outage", "coverage", "support")}


# Step links (device-maker help pages): linked only, never fetched into the index.
DEVICE_MAKER_HOSTS = ("apple.com", "support.google.com", "samsung.com")


def _device_maker_url(url) -> bool:
    if not isinstance(url, str):
        return False
    parts = urlsplit(url)
    host = parts.hostname or ""
    return parts.scheme == "https" and any(
        host == h or (h != "support.google.com" and host.endswith("." + h)) for h in DEVICE_MAKER_HOSTS
    )


class _Loader(yaml.SafeLoader):
    """YAML 1.1 reads on/off/yes/no as booleans; here they are button ids and the step `on:` key."""


_Loader.yaml_implicit_resolvers = {
    ch: [r for r in resolvers if r[0] != "tag:yaml.org,2002:bool"]
    for ch, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
_Loader.add_implicit_resolver("tag:yaml.org,2002:bool", re.compile(r"^(?:true|false)$"), list("tf"))


def load_yaml(path: Path) -> dict:
    return yaml.load(path.read_text(encoding="utf-8"), Loader=_Loader)


def load_playbooks(folder: Path = PLAYBOOK_DIR) -> dict[str, dict]:
    """All playbooks by id. Files starting with "_" (shared snippets) are skipped."""
    return {p.stem: load_yaml(p) for p in sorted(folder.glob("*.yaml")) if not p.name.startswith("_")}


def load_shared(folder: Path = PLAYBOOK_DIR) -> dict:
    return load_yaml(folder / "_shared.yaml")


def _text_ok(value) -> bool:
    return isinstance(value, dict) and isinstance(value.get("en"), str) and value["en"].strip() != ""


def _check_condition(cond, where: str, errors: list[str]) -> None:
    if not isinstance(cond, dict) or not cond:
        errors.append(f"{where}: condition must be a non-empty mapping")
        return
    for key, value in cond.items():
        allowed = CONDITION_VALUES.get(key)
        if allowed is None:
            errors.append(f"{where}: unknown condition key {key!r}")
            continue
        for v in value if isinstance(value, list) else [value]:
            if v not in allowed:
                errors.append(f"{where}: {key} can't be {v!r}")


def step_texts(step: dict) -> list[str]:
    """Every English string a step can show (say, label, why, warning, how, link labels)."""
    texts = [step[f]["en"] for f in TEXT_FIELDS if _text_ok(step.get(f))]
    texts += [link["label"]["en"] for link in step.get("links") or [] if _text_ok(link.get("label"))]
    how = step.get("how") or {}
    if _text_ok(how):
        texts.append(how["en"])
    texts += [how[d]["en"] for d in DEVICE_KEYS if _text_ok(how.get(d))]
    return texts


def validate(pb: dict, playbook_ids: set[str], file_id: str | None = None) -> list[str]:
    """Return a list of problems (empty = valid)."""
    errors: list[str] = []
    pid = pb.get("id", "?")
    if file_id is not None and pid != file_id:
        errors.append(f"{file_id}: id {pid!r} doesn't match the file name")
    if pb.get("area") not in buttons.AREAS:
        errors.append(f"{pid}: bad area {pb.get('area')!r}")
    for field in ("title", "intro", "tip"):
        if not _text_ok(pb.get(field)):
            errors.append(f"{pid}: {field}.en missing")
    intents = pb.get("intents") or {}
    for lang in ("en", "es"):
        if len(intents.get(lang) or []) < 5:
            errors.append(f"{pid}: needs 5+ intents.{lang}")

    requires = pb.get("requires") or []
    for slot in requires:
        if slot not in buttons.SLOTS:
            errors.append(f"{pid}: unknown slot {slot!r} in requires")

    steps = pb.get("steps") or []
    step_ids = [s.get("id") for s in steps]
    if len(set(step_ids)) != len(step_ids):
        errors.append(f"{pid}: duplicate step ids")
    targets = set(step_ids) | set(TERMINALS) | {f"playbook:{i}" for i in playbook_ids}

    for rule in pb.get("triage") or []:
        _check_condition(rule.get("when"), f"{pid} triage", errors)
        if rule.get("goto") not in targets:
            errors.append(f"{pid} triage: bad goto {rule.get('goto')!r}")

    for step in steps:
        where = f"{pid}.{step.get('id')}"
        if not _text_ok(step.get("say")):
            errors.append(f"{where}: say.en missing")
        for field in ("label", "why", "warning"):
            if field in step and not _text_ok(step[field]):
                errors.append(f"{where}: {field} needs en")
        how = step.get("how")
        if how is not None and not _text_ok(how):
            if not isinstance(how, dict) or not how or set(how) - set(DEVICE_KEYS):
                errors.append(f"{where}: how must be {{en}} or per device ({', '.join(DEVICE_KEYS)})")
            elif not all(_text_ok(v) for v in how.values()):
                errors.append(f"{where}: every how variant needs en")
        if step.get("risk") not in (None, "low", "high"):
            errors.append(f"{where}: risk must be low or high")
        if step.get("risk") == "high" and not _text_ok(step.get("warning")):
            errors.append(f"{where}: risk: high needs a warning")
        for link in step.get("links") or []:
            if not (isinstance(link, dict) and _text_ok(link.get("label")) and _device_maker_url(link.get("url"))):
                errors.append(f"{where}: links need a label and an https url on {', '.join(DEVICE_MAKER_HOSTS)}")
        if step.get("helper") not in (None, *HELPERS):
            errors.append(f"{where}: unknown helper {step.get('helper')!r}")
        if "only_if" in step:
            _check_condition(step["only_if"], f"{where} only_if", errors)
        for answer, target in (step.get("on") or {}).items():
            known = answer in buttons.ALL or any(answer in v for v in CHECK_VALUES.values())
            if not known:
                errors.append(f"{where} on: unknown answer {answer!r}")
            if target not in targets:
                errors.append(f"{where} on: bad target {target!r}")
        for text in step_texts(step) + [pb.get("intro", {}).get("en", "")]:
            for name in re.findall(r"{(\w+)}", text):
                slot = SLOT_FOR_PLACEHOLDER.get(name)
                if slot is None:
                    errors.append(f"{where}: unknown placeholder {{{name}}}")
                elif slot not in requires:
                    errors.append(f"{where}: uses {{{name}}} but doesn't require {slot}")

    for link in pb.get("links") or []:
        if link not in LINKS:
            errors.append(f"{pid}: unknown link {link!r}")
    return errors
