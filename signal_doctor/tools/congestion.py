"""congestion_check: question-based guess at Wi-Fi channel crowding (a browser can't scan Wi-Fi)."""

QUESTIONS = ("apartment", "many_networks", "evenings")


def congestion_check(answers: dict[str, str]) -> dict:
    """answers: slot -> button id, e.g. {"apartment": "apartment_yes"}. Two or more yes -> likely."""
    yes = sum(answers.get(q) == f"{q}_yes" for q in QUESTIONS)
    if yes >= 2:
        return {"verdict": "likely", "suggestion": "use_5ghz_near_box"}
    return {"verdict": "unlikely", "suggestion": "check_devices"}
