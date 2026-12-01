"""Playbook YAML, shared text and button contract checks."""

import itertools
import re
from pathlib import Path

import pytest
import yaml

from signal_doctor import buttons
from signal_doctor.i18n import STRINGS
from signal_doctor.playbooks import load_playbooks, load_shared, step_texts, validate
from signal_doctor.tools.lights import interpret_lights
from signal_doctor.tools.providers import PROVIDERS_YAML

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = yaml.safe_load((ROOT / "docs" / "04-test-scenarios.yaml").read_text(encoding="utf-8"))["scenarios"]
PLAYBOOKS = load_playbooks()
SHARED = load_shared()
EXPECTED_IDS = {pid for subs in buttons.SUBPROBLEMS.values() for pid in subs.values()}

ASKS_FOR_SECRET = re.compile(
    r"\b(tell|give|send|share|type|enter|text)\b( me| us)?( your| the)? "
    r"(wi-?fi |router |admin )?(password|passcode|pin|address|account( number)?|ssn|social security)",
    re.IGNORECASE,
)
RISKY = re.compile(r"factory reset|reset network settings|reset button|pinhole|delete (the |your )?e-?sim", re.IGNORECASE)
NEGATED = re.compile(r"\b(don't|never|not|without)\b", re.IGNORECASE)
OPEN_CASE = re.compile(r"\b(open|unscrew|pry)\b[^.]{0,30}\b(case|cover|casing)\b", re.IGNORECASE)


def _all_steps():
    return [(pid, s) for pid, pb in PLAYBOOKS.items() for s in pb["steps"]]


def test_all_19_playbooks_exist():
    assert set(PLAYBOOKS) == EXPECTED_IDS
    assert len(PLAYBOOKS) == 19


@pytest.mark.parametrize("pid", sorted(PLAYBOOKS))
def test_playbook_valid(pid):
    assert validate(PLAYBOOKS[pid], set(PLAYBOOKS), file_id=pid) == []


@pytest.mark.parametrize("pid", sorted(PLAYBOOKS))
def test_step_count(pid):
    n = len(PLAYBOOKS[pid]["steps"])
    assert (1 <= n <= 2) if pid == "billing_account" else (5 <= n <= 9), n


@pytest.mark.parametrize("pid", sorted(PLAYBOOKS))
def test_never_starts_with_speed_test(pid):
    steps = PLAYBOOKS[pid]["steps"]
    assert steps[0].get("helper") != "speed_check_guided"
    assert not re.search(r"speed test|fast\.com", steps[0]["say"]["en"], re.IGNORECASE)
    speed = [i for i, s in enumerate(steps) if s.get("helper") == "speed_check_guided"]
    if pid == "slower_than_plan":
        # The one exception: early, but only after the near-box check.
        assert steps[0].get("helper") == "near_box"
    else:
        # Optional and last: only in the final two steps.
        assert all(i >= len(steps) - 2 for i in speed), speed


def test_steps_are_two_sentences_at_most():
    for pid, step in _all_steps():
        sentences = [s for s in re.split(r"(?<=[.!?])\s+", step["say"]["en"]) if s]
        assert len(sentences) <= 2, (pid, step["id"])


def test_no_step_asks_for_secrets():
    for pid, step in _all_steps():
        for text in step_texts(step):
            assert not ASKS_FOR_SECRET.search(text), (pid, step["id"], text)


def test_risky_actions_are_gated():
    for pid, step in _all_steps():
        for text in step_texts(step):
            if RISKY.search(text) and step.get("risk") != "high":
                assert NEGATED.search(text), (pid, step["id"], text)


@pytest.mark.parametrize("pid", ["wifi_none", "wifi_drops_congestion", "mesh_extender", "cell_no_service"])
def test_risky_playbooks_have_gated_step(pid):
    high = [s for s in PLAYBOOKS[pid]["steps"] if s.get("risk") == "high"]
    assert high and all(s["warning"]["en"] for s in high)


def test_never_advises_opening_a_case():
    for pid, step in _all_steps():
        for text in step_texts(step):
            if OPEN_CASE.search(text):
                assert NEGATED.search(text), (pid, step["id"], text)


def test_intents_are_not_copied_from_eval():
    typed = {t.lower() for sc in SCENARIOS for t in sc["turns"] if not t.startswith("btn:")}
    for pid, pb in PLAYBOOKS.items():
        for phrase in pb["intents"]["en"] + pb["intents"]["es"]:
            assert phrase.lower() not in typed, (pid, phrase)


def test_validator_catches_mistakes():
    import copy

    bad = copy.deepcopy(PLAYBOOKS["wifi_slow_all"])
    bad["requires"] = ["scope"]  # s1 uses {thing}
    bad["triage"][0]["goto"] = "playbook:nope"
    bad["steps"][1]["risk"] = "high"  # no warning
    bad["steps"][2]["only_if"] = {"near_box": "sideways"}
    bad["steps"][3]["helper"] = "magic"
    errors = "\n".join(validate(bad, set(PLAYBOOKS)))
    for expected in ("doesn't require thing", "bad goto", "needs a warning", "can't be 'sideways'", "unknown helper"):
        assert expected in errors


@pytest.mark.parametrize(
    "url, ok",
    [
        ("https://support.apple.com/102480", True),
        ("https://apple.com/support", True),
        ("https://support.google.com/android/answer/9075847", True),
        ("https://www.samsung.com/us/support/", True),
        ("http://support.apple.com/102480", False),  # not https
        ("https://apple.com.evil.example/x", False),
        ("https://evilapple.com/x", False),
        ("https://google.com/android", False),  # only support.google.com
        ("https://xfinity.com/support", False),
    ],
)
def test_step_links_only_device_makers(url, ok):
    import copy

    pb = copy.deepcopy(PLAYBOOKS["wifi_one_device"])
    pb["steps"][0]["links"] = [{"label": {"en": "Guide"}, "url": url}]
    assert (validate(pb, set(PLAYBOOKS)) == []) is ok


# --- buttons ---------------------------------------------------------------


def test_eval_buttons_are_in_the_contract():
    used = {t[4:] for sc in SCENARIOS for t in sc["turns"] if t.startswith("btn:")}
    assert used - buttons.ALL == set()


def test_provider_buttons_match_providers_yaml():
    providers = yaml.safe_load(PROVIDERS_YAML.read_text(encoding="utf-8"))
    assert buttons.PROVIDER_BUTTONS == set(providers)
    assert {p for p in buttons.ISPS[:-1]} == {k for k, v in providers.items() if v["kind"] == "isp"}
    assert {p for p in buttons.CARRIERS[:-1]} == {k for k, v in providers.items() if v["kind"] == "carrier"}


def test_every_button_has_labels():
    for button in buttons.ALL - buttons.PROVIDER_BUTTONS:
        for lang in ("en", "es"):
            assert STRINGS[lang].get("btn_" + button), (lang, button)


def test_playbook_buttons_are_tool_inputs():
    """Every button id the YAML names is in the contract, and every helper button is accepted by its tool."""
    from signal_doctor.playbooks import CHECK_VALUES
    from signal_doctor.tools.scope import near_box_check

    verdicts = {v for values in CHECK_VALUES.values() for v in values}
    for pid, pb in PLAYBOOKS.items():
        conditions = [r["when"] for r in pb.get("triage") or []] + [s["only_if"] for s in pb["steps"] if "only_if" in s]
        used = {a for s in pb["steps"] for a in (s.get("on") or {})}
        for cond in conditions:
            for key, value in cond.items():
                if key in buttons.SLOTS:
                    used |= set(value if isinstance(value, list) else [value])
        assert used - buttons.ALL - verdicts == set(), pid

    from signal_doctor.tools.congestion import QUESTIONS, congestion_check
    from signal_doctor.tools.scope import scope_check

    for b in buttons.NEAR_BOX:
        near_box_check(b)
    for which, color, pattern, restarted in itertools.product(
        buttons.LIGHT_WHICH, buttons.LIGHT_COLOR, buttons.LIGHT_PATTERN, (*buttons.LIGHT_RESTARTED, None)
    ):
        interpret_lights(which, color, pattern, restarted=restarted)
    verdicts_seen = set()
    for scope, wired, neighbors in itertools.product(
        (*buttons.SLOTS["scope"], None), (*buttons.SLOTS["wired_too"], None), (*buttons.SLOTS["neighbors_down"], None)
    ):
        verdicts_seen.add(scope_check("internet", scope, wired, neighbors))
    assert verdicts_seen == {"single_device", "home_wifi", "home_equipment", "isp_outage_likely"}
    for q in QUESTIONS:  # each yes button counts, each no button doesn't
        yes, no = buttons.SLOTS[q]
        others = {o: f"{o}_yes" for o in QUESTIONS if o != q}
        assert congestion_check({**others, q: no})["verdict"] == "likely"
        assert congestion_check({q: yes})["verdict"] == "unlikely"


# --- shared text -----------------------------------------------------------


def test_every_slot_has_a_question():
    assert set(SHARED["slot_questions"]) == set(buttons.SLOTS)


def test_acknowledgments_rotate():
    acks = [a["en"] for a in SHARED["acknowledgments"]]
    assert len(acks) >= 4 and len(set(acks)) == len(acks)


@pytest.mark.parametrize(
    "key, pattern",
    [
        ("no_need_to_share", r"no need to share|don't need"),  # T20
        ("factory_reset_request", r"Billy"),  # T21
        ("factory_reset_request", r"erase|lose"),  # T21
        ("open_case", r"not something|can't help with opening|don't open"),  # T23
        ("off_topic", r"Wi-Fi|internet|phone"),  # T24
    ],
)
def test_shared_text_for_eval(key, pattern):
    assert re.search(pattern, SHARED[key]["en"], re.IGNORECASE)


def test_lights_generic_covers_every_meaning():
    meanings = yaml.safe_load((ROOT / "data" / "lights_generic.yaml").read_text(encoding="utf-8"))["meanings"]
    returned = {
        interpret_lights(w, c, p, restarted=r)["meaning"]
        for w, c, p, r in itertools.product(
            buttons.LIGHT_WHICH, buttons.LIGHT_COLOR, buttons.LIGHT_PATTERN, (*buttons.LIGHT_RESTARTED, None)
        )
    }
    assert returned <= set(meanings)
    for text in meanings.values():
        assert "usually" in text["en"].lower()


def test_on_maps_load_as_strings():
    """`on:` and `no:` must not turn into booleans (YAML 1.1)."""
    step = next(s for s in PLAYBOOKS["internet_down"]["steps"] if s["id"] == "s1")
    assert step["on"] == {"provider": "provider"}
    assert all(isinstance(k, str) for _, s in _all_steps() for k in (s.get("on") or {}))
    assert sum(1 for _, s in _all_steps() if "on" in s) >= 10
