"""congestion_check: question-based guess at Wi-Fi channel crowding (a browser can't scan Wi-Fi)."""

QUESTIONS = ("apartment", "many_networks", "evenings")


def congestion_check(answers: dict[str, bool]) -> dict:
    """answers: {"apartment": bool, "many_networks": bool, "evenings": bool}. Two or more yes -> likely."""
    yes = sum(bool(answers.get(q)) for q in QUESTIONS)
    if yes >= 2:
        return {"verdict": "likely", "suggestion": "use_5ghz_near_box"}
    return {"verdict": "unlikely", "suggestion": "check_devices"}
