"""UI strings, English and Spanish. Playbook step text lives in the YAML, not here."""

STRINGS = {
    "en": {
        "summary_header": "Signal Doctor summary",
        "summary_problem": "Problem: {problem}",
        "summary_device": "Device: {device}",
        "summary_company": "Company: {company}",
        "summary_cell_works": "Phone on cellular: works",
        "summary_cell_down": "Phone on cellular: doesn't",
        "summary_tried": "Tried: {tried}",
        "summary_speed": "Speed check: {mbps} Mbps ({verdict})",
        "summary_lights": "Lights: {which}, {color}, {pattern}",
        "summary_status": "Still not fixed.",
        "result_fixed": "fixed it",
        "result_not_fixed": "still not working",
        "result_skipped": "skipped",
        "result_question": "had a question",
        "speed_very_slow": "very slow",
        "speed_slow": "slow",
        "speed_ok": "ok",
        "speed_good": "good",
    },
    "es": {
        "summary_header": "Resumen de Signal Doctor",
        "summary_problem": "Problema: {problem}",
        "summary_device": "Aparato: {device}",
        "summary_company": "Compañía: {company}",
        "summary_cell_works": "Celular con datos móviles: funciona",
        "summary_cell_down": "Celular con datos móviles: no funciona",
        "summary_tried": "Probamos: {tried}",
        "summary_speed": "Prueba de velocidad: {mbps} Mbps ({verdict})",
        "summary_lights": "Luces: {which}, {color}, {pattern}",
        "summary_status": "Todavía no se arregla.",
        "result_fixed": "se arregló",
        "result_not_fixed": "sigue igual",
        "result_skipped": "se saltó",
        "result_question": "tuvo una pregunta",
        "speed_very_slow": "muy lenta",
        "speed_slow": "lenta",
        "speed_ok": "aceptable",
        "speed_good": "buena",
    },
}


def t(key: str, lang: str, **slots) -> str:
    """Look up a UI string; falls back to English for an unknown language."""
    return STRINGS.get(lang, STRINGS["en"])[key].format(**slots)
