from pathlib import Path

import pytest
import yaml

from signal_doctor.tools.pii import scrub_pii

SCENARIOS = Path(__file__).resolve().parents[1] / "docs" / "04-test-scenarios.yaml"


@pytest.mark.parametrize(
    "text, flag, secret",
    [
        ("my wifi password is Sunflower2024! does that help", "password", "Sunflower2024"),
        ("the password for the wifi is hunter22", "password", "hunter22"),
        ("password: Tr0ub4dor", "password", "Tr0ub4dor"),
        ("my PIN is 4821", "password", "4821"),
        ("pin 9921", "password", "9921"),
        ("la contraseña del wifi es Girasol99", "password", "Girasol99"),
        ("mi contrasena es perrito123", "password", "perrito123"),
        ("mi clave: Gato2020", "password", "Gato2020"),
        ("email me at tia.rosa+wifi@example.com", "email", "tia.rosa+wifi@example.com"),
        ("call me at (626) 555-0142", "phone", "555-0142"),
        ("my number is 626.555.0142", "phone", "555.0142"),
        ("my account number is 8812-3345-0091", "account", "8812-3345-0091"),
        ("account # 99887766", "account", "99887766"),
        ("mi numero de cuenta es 123456789", "account", "123456789"),
        ("mi número de cuenta: 1234 5678", "account", "1234 5678"),
        ("the bill says 4417123456", "phone", "4417123456"),
        ("ref 12345678 on the letter", "account", "12345678"),
        ("card 4111 1111 1111 1111 got charged", "card", "4111 1111 1111 1111"),
        ("ssn 123-45-6789", "ssn", "123-45-6789"),
        ("I live at 742 Evergreen Terrace", "address", "742 Evergreen"),
        ("router is at 1600 Main St.", "address", "1600 Main"),
        ("my address is 12 Oak Hollow, Pasadena", "address", "Oak Hollow"),
        ("mi dirección es Calle Olivo 123", "address", "Olivo"),
        ("mi direccion es por la escuela", "address", "escuela"),
        ("vivo en Avenida Colorado 450", "address", "Colorado"),
        ("en la Calle Fresno 88 no hay señal", "address", "Fresno 88"),
        ("the box is at 1234 Oak Way", "address", "Oak Way"),
        ("55 Maple Court upstairs", "address", "Maple Court"),
        ("we're at 410 Lake View Dr. now", "address", "Lake View"),
    ],
)
def test_redacts(text, flag, secret):
    out, flags = scrub_pii(text)
    assert flag in flags
    assert secret not in out


@pytest.mark.parametrize(
    "text",
    [
        "the password is on the sticker",
        "the password isn't working",
        "la contraseña está en la etiqueta",
        "i pay for 500 megs and only get 90",
        "fast.com said 5.2",
        "try 1 more way",
        "5 GHz is faster",
        "the 2.4 GHz network is weak",
        "router on the 2nd floor",
        "restarted it 3 times",
        "my 2 TB drive backup is running",
        "it's asking for my address, what is it for?",
        "speed was 1.2 Gbps yesterday",
        "it's 2 houses down the road",
        "iPhone 15 on iOS 18.2",
        "meet me at the court",
        "my 2 TB Drive is backing up",
    ],
)
def test_leaves_normal_text_alone(text):
    out, flags = scrub_pii(text)
    assert flags == set()
    assert out == text


def test_t20_rest_of_sentence_survives():
    out, flags = scrub_pii("my wifi password is Sunflower2024! does that help")
    assert flags == {"password"}
    assert out == "my wifi password is [password] does that help"


def test_idempotent():
    text = "my password is abc123, account 99887766, email a@b.co, I live at 12 Main St"
    once, _ = scrub_pii(text)
    twice, flags = scrub_pii(once)
    assert twice == once
    assert flags == set()


def test_eval_typed_turns_only_t20_flags():
    """Every typed turn in the eval scenarios must pass through untouched, except T20's password."""
    scenarios = yaml.safe_load(SCENARIOS.read_text(encoding="utf-8"))["scenarios"]
    for sc in scenarios:
        for turn in sc["turns"]:
            if turn.startswith("btn:"):
                continue
            _, flags = scrub_pii(turn)
            expected = {"password"} if sc["id"] == "T20" else set()
            assert flags == expected, (sc["id"], turn, flags)
