"""translate_playbooks.py write-back and checks. No API calls."""

import importlib.util
from pathlib import Path

import yaml

_spec = importlib.util.spec_from_file_location(
    "translate_playbooks", Path(__file__).resolve().parents[1] / "scripts" / "translate_playbooks.py"
)
tp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tp)

SAMPLE = """# a comment that must survive
title: {en: "Wi-Fi is slow"}
done: {en: "Already done", es: "Ya está"}
greeting:
  en: "Hi! Say \\"hola\\"."
steps:
  - id: s1
    say: {en: "Restart {device}."}
    how:
      iphone: {en: "Open Settings."}
"""


def test_collect_skips_existing_es():
    texts = []
    tp.collect(yaml.safe_load(SAMPLE), texts)
    assert texts == ["Wi-Fi is slow", 'Hi! Say "hola".', "Restart {device}.", "Open Settings."]


def test_write_es_round_trip():
    es_for = {
        "Wi-Fi is slow": "El Wi-Fi está lento",
        'Hi! Say "hola".': '¡Hola! Di "hola".',
        "Restart {device}.": "Reinicia {device}.",
        "Open Settings.": "Abre Ajustes.",
    }
    out = tp.write_es(SAMPLE, es_for)
    assert out.startswith("# a comment that must survive")
    data = yaml.safe_load(out)
    assert data["title"] == {"en": "Wi-Fi is slow", "es": "El Wi-Fi está lento"}
    assert data["done"]["es"] == "Ya está"
    assert data["greeting"]["es"] == '¡Hola! Di "hola".'
    assert data["steps"][0]["say"]["es"] == "Reinicia {device}."
    assert data["steps"][0]["how"]["iphone"]["es"] == "Abre Ajustes."
    assert tp.write_es(out, es_for) == out  # running twice changes nothing
    left = []
    tp.collect(data, left)
    assert left == []


def test_check_rejects_bad_translations():
    assert tp.check("Restart {device}.", "Reinicia tu teléfono.") == "placeholders changed"
    assert tp.check("Hi", "Hi") == "empty or unchanged"
    assert tp.check("Hi", " ") == "empty or unchanged"
    assert tp.check("Restart {device}.", "Reinicia {device}.") is None


_spec2 = importlib.util.spec_from_file_location(
    "apply_spanish_review", Path(__file__).resolve().parents[1] / "scripts" / "apply_spanish_review.py"
)
ar = importlib.util.module_from_spec(_spec2)
_spec2.loader.exec_module(ar)


def test_apply_fix_yaml_flow_and_block():
    text = 'a: {en: "Hi", es: "Hola"}\nb:\n  en: "Hi"\n  es: "Hola"\nc: {en: "Bye", es: "Hola"}\n'
    out, n = ar.fix_yaml(text, "Hi", "Hola", "¡Qué onda!")
    assert n == 2
    data = yaml.safe_load(out)
    assert data["a"]["es"] == data["b"]["es"] == "¡Qué onda!"
    assert data["c"]["es"] == "Hola"  # different English, untouched


def test_apply_fix_i18n_button_and_string():
    text = (
        'STRINGS = {\n    "en": {\n        "x": "Same",\n    },\n    "es": {\n        "x": "Same",\n    },\n}\n'
        '_BUTTONS = {\n    "wifi": ("Wi-Fi", "Wi-Fi"),\n    "cell": ("Cell phone", "Celular"),\n}\n'
    )
    out, n = ar.fix_i18n(text, "btn_cell", "Celular", "Cel")
    assert n == 1 and '"cell": ("Cell phone", "Cel"),' in out
    out, n = ar.fix_i18n(out, "x", "Same", "Igual")
    assert n == 1 and '"en": {\n        "x": "Same"' in out and '"x": "Igual"' in out


def test_review_csv_covers_every_translated_text():
    import csv

    with ar.CSV.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert sum(r["file"].startswith("--- END OF PRIORITY 1") for r in rows) == 1
    in_csv = {r["en"] for r in rows}
    texts = []
    for p in ar.YAML_FILES:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                if isinstance(node.get("en"), str):
                    texts.append(node["en"])
                stack.extend(v for k, v in node.items() if k != "intents")
            elif isinstance(node, list):
                stack.extend(node)
    assert set(texts) - in_csv == set()
