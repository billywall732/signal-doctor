"""scrub_pii: redact personal details from typed text (English and Spanish).

Runs on every typed message before anything else. Never logs or stores the input.
"""

import re

_I = re.IGNORECASE

# Words that follow "password is" in harmless sentences ("the password is on the sticker").
_NOT_A_SECRET = (
    r"(?:on|in|the|a|an|my|not|wrong|incorrect|written|printed|correct|right|el|la|en|un|una|mi|no|"
    r"incorrecta|correcta|escrita|abajo|atr[aá]s|below|under|behind|there|here|ah[ií])\b"
)

# Suffixes that are everyday words (way, drive, place, court) have their own Capitalized-only rule below.
_STREET_SUFFIX = r"(?:street|st|avenue|ave|road|rd|boulevard|blvd|lane|ln|terrace|parkway|pkwy|highway|hwy)\.?"

# (flag, pattern, replacement). Order matters: more specific patterns run first.
_RULES = [
    ("email", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"), "[email]"),
    ("ssn", re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[ssn]"),
    # Card candidates are checked with Luhn in _card(); see scrub_pii.
    ("phone", re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)"), "[phone]"),
    (
        "account",
        re.compile(
            r"\b(?:account|acct|cuenta)(?:\s+(?:number|no\.?|num|n[uú]mero))?\s*(?:is|es|:|#|=)?\s*#?\d[\d -]{3,}\d",
            _I,
        ),
        "[account]",
    ),
    (
        "address",
        re.compile(
            r"\b(?:my\s+(?:home\s+)?address\s*(?:is|'s|:)|i\s+live\s+at|mi\s+direcci[oó]n\s*(?:es|:)|vivo\s+en)"
            r"\s+[^.?!\n]+",
            _I,
        ),
        "[address]",
    ),
    (
        "address",
        re.compile(rf"\b\d{{1,6}}\s+(?:[NSEW]\.?\s+)?(?:[A-Za-z]+\s+){{1,2}}{_STREET_SUFFIX}(?=\W|$)", _I),
        "[address]",
    ),
    (
        # Everyday-word suffixes only with Capitalized street names ("1234 Oak Way"), so "my 2 TB drive" passes.
        "address",
        re.compile(r"\b\d{2,6}\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\s+(?:Way|Drive|Dr|Place|Pl|Court|Ct)\b\.?"),
        "[address]",
    ),
    (
        "address",
        re.compile(
            r"\b(?:calle|avenida|avda\.?|av\.|camino|carretera|boulevard|bulevar|paseo)\s+"
            r"(?:[A-Za-zÁÉÍÓÚÑáéíóúñ]+\s+){1,3}#?\d{1,6}\b",
            _I,
        ),
        "[address]",
    ),
    (
        "password",
        re.compile(
            r"\b(?P<kw>password|passcode|passwd|pw|pin|contrase(?:ñ|n)a|clave)\b"
            # shortcut: "la clave es <word>" ("the key is…") gets flagged too; tighten if eval shows it.
            r"(?P<mid>(?:\s+[\w-]+){0,3}?\s*(?:(?:is|was|es|era)\b|[=:])\s*|'s\s+|\s+(?=\d{4,8}\b))"
            rf"(?!{_NOT_A_SECRET})(?P<secret>\S+)",
            _I,
        ),
        None,  # keeps the keyword, replaces only the secret
    ),
    ("account", re.compile(r"(?<![\d.])\d{7,}(?![\d.])"), "[account]"),
]

_CARD = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")


def _luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2:
            n = n * 2 - 9 if n > 4 else n * 2
        total += n
    return total % 10 == 0


def scrub_pii(text: str) -> tuple[str, set[str]]:
    """Return (redacted text, flags). Flags: email, ssn, card, phone, account, address, password."""
    flags: set[str] = set()

    def card(m: re.Match) -> str:
        if _luhn_ok(re.sub(r"\D", "", m.group())):
            flags.add("card")
            return "[card]"
        return m.group()

    text = _CARD.sub(card, text)
    for flag, pattern, repl in _RULES:
        if repl is None:
            new = pattern.sub(lambda m: m.group("kw") + m.group("mid") + "[password]", text)
        else:
            new = pattern.sub(repl, text)
        if new != text:
            flags.add(flag)
            text = new
    return text, flags
