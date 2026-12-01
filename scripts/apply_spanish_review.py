"""Write the reviewer's "fix" cells from docs/spanish-review.csv back into the YAML and i18n.py.

    python scripts/apply_spanish_review.py            # show what would change
    python scripts/apply_spanish_review.py --write    # change the files

A fix replaces the current es everywhere the same English text appears with that es.
Fixes that change {placeholders} are refused.
"""

import argparse
import csv
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "docs" / "spanish-review.csv"
I18N = ROOT / "signal_doctor" / "i18n.py"
YAML_FILES = sorted((ROOT / "data" / "playbooks").glob("*.yaml")) + [ROOT / "data" / "lights_generic.yaml"]

_Q = r'"(?:[^"\\]|\\.)*"'
_FLOW = re.compile(rf"(\{{en: )({_Q})(, es: )({_Q})")
_BLOCK = re.compile(rf"^(\s*en: )({_Q})(\s*\n\s*es: )({_Q})", re.MULTILINE)


def placeholders(text: str) -> set[str]:
    return set(re.findall(r"{\w+}", text))


def fix_yaml(text: str, en: str, old: str, new: str) -> tuple[str, int]:
    count = 0

    def swap(m: re.Match) -> str:
        nonlocal count
        if yaml.safe_load(m.group(2)) == en and yaml.safe_load(m.group(4)) == old:
            count += 1
            return m.group(1) + m.group(2) + m.group(3) + json.dumps(new, ensure_ascii=False)
        return m.group(0)

    text = _FLOW.sub(swap, text)
    text = _BLOCK.sub(swap, text)
    return text, count


def fix_i18n(text: str, key: str, old: str, new: str) -> tuple[str, int]:
    """Button labels: "id": ("en", "es"). Other strings: "key": "es" inside the "es" block."""
    old_lit, new_lit = json.dumps(old, ensure_ascii=False), json.dumps(new, ensure_ascii=False)
    if key.startswith("btn_"):
        pattern = re.compile(rf'("{re.escape(key[4:])}": \({_Q}, ){re.escape(old_lit)}(\))')
        return pattern.subn(lambda m: m.group(1) + new_lit + m.group(2), text)
    es_start = text.index('"es": {')
    head, tail = text[:es_start], text[es_start:]
    pattern = re.compile(rf'^(\s*"{re.escape(key)}": ){re.escape(old_lit)}(,?)$', re.MULTILINE)
    tail, n = pattern.subn(lambda m: m.group(1) + new_lit + m.group(2), tail, count=1)
    return head + tail, n


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true", help="change the files (default: report only)")
    args = parser.parse_args()

    with CSV.open(encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if (r.get("fix") or "").strip()]

    texts = {p: p.read_text(encoding="utf-8") for p in [*YAML_FILES, I18N]}
    refused, changed = [], []
    for r in rows:
        en, old, new = r["en"], r["es"], r["fix"].strip()
        if placeholders(new) != placeholders(en):
            refused.append(f"{r['file']} {r['key']}: placeholders must be {sorted(placeholders(en))}: {new!r}")
            continue
        hits = 0
        if r["file"].endswith("i18n.py"):
            texts[I18N], n = fix_i18n(texts[I18N], r["key"], old, new)
            hits += n
        for p in YAML_FILES:
            texts[p], n = fix_yaml(texts[p], en, old, new)
            hits += n
        if hits:
            changed.append(f"{r['file']} {r['key']} ({hits}x): {old!r} -> {new!r}")
        else:
            refused.append(f"{r['file']} {r['key']}: current es not found (already changed?): {old!r}")

    for line in changed:
        print("changed:", line)
    for line in refused:
        print("refused:", line)
    print(f"{len(changed)} fixes, {len(refused)} refused, {len(rows)} filled rows")

    if args.write:
        for p, text in texts.items():
            if p.suffix == ".yaml":
                yaml.safe_load(text)  # never write a file that no longer parses
            else:
                compile(text, str(p), "exec")
            if text != p.read_text(encoding="utf-8"):
                p.write_text(text, encoding="utf-8")
        print("files written")
    elif changed:
        print("dry run: add --write to change the files")
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
