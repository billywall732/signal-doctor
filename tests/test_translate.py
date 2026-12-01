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
