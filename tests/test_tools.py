import pytest

from signal_doctor.buttons import NEAR_BOX
from signal_doctor.tools.congestion import congestion_check
from signal_doctor.tools.lights import interpret_lights
from signal_doctor.tools.pii import scrub_pii
from signal_doctor.tools.providers import FCC_BROADBAND_MAP, provider_links
from signal_doctor.tools.safety import safety_check
from signal_doctor.tools.scope import near_box_check, scope_check
from signal_doctor.tools.speed_test import interpret_speed_test
from signal_doctor.tools.summary import MAX_CHARS, make_summary


@pytest.mark.parametrize(
    "down, verdict",
    [(0, "very_slow"), (9.99, "very_slow"), (10, "slow"), (24.99, "slow"), (25, "ok"),
     (99.99, "ok"), (100, "good"), ("5", "very_slow"), ("fast.com said 5.2", "very_slow"),
     ("90 Mbps", "ok"), ("1.2 Gbps", "good"), ("12,5", "slow")],
)
def test_speed_thresholds(down, verdict):
    assert interpret_speed_test(down)["verdict"] == verdict


def test_speed_parsing_and_plan():
    assert interpret_speed_test("1.2 Gbps")["mbps"] == 1200
    assert interpret_speed_test("fast.com said 5.2")["mbps"] == 5.2
    assert interpret_speed_test("i pay for 500 megs and only get 90")["mbps"] == 90  # T14: last number
    assert interpret_speed_test(90, plan_mbps=500)["below_plan"] is True
    assert interpret_speed_test(300, plan_mbps=500)["below_plan"] is False
    assert interpret_speed_test(90)["below_plan"] is None


def test_speed_no_number_is_unknown():
    assert interpret_speed_test("I don't know")["verdict"] == "unknown"


@pytest.mark.parametrize(
    "answer, near_box, branch",
    [("near_better", "better", "coverage"), ("near_same", "same", "restart"), ("near_where", "unknown", "show_how")],
)
def test_near_box(answer, near_box, branch):
    assert near_box_check(answer) == {"near_box": near_box, "branch": branch}


def test_scope_eval_paths():
    # T09: internet_down never asks scope; wired too + neighbors down -> outage
    assert scope_check("internet", wired_too="wired_too_yes", neighbors_down="neighbors_down_yes") == "isp_outage_likely"
    # T10: neighbors unknown -> home equipment (then the lights check decides)
    assert scope_check("internet", wired_too="wired_too_yes", neighbors_down="neighbors_unknown") == "home_equipment"
    assert scope_check("internet", wired_too="wired_too_unknown") == "home_equipment"
    assert scope_check("wifi", scope="all_devices", wired_too="wired_too_no") == "home_wifi"
    assert scope_check("wifi", scope="one_device") == "single_device"
    assert scope_check("cell", scope="all_devices") == "cell_network"


@pytest.mark.parametrize(
    "which, color, pattern, restarted, next_",
    [
        ("light_internet", "red", "solid", None, "provider"),  # T10
        ("light_power", "green", "blinking", "just_restarted", "wait"),  # T11
        ("light_power", "off", "off", None, "check_power"),
        ("light_power", "green", "solid", None, "continue"),
        ("light_wifi", "white", "blinking", "not_restarted", "wait"),
        ("light_power", "red", "solid", None, "light_guide"),
        ("light_internet", "purple", "solid", None, "light_guide"),
    ],
)
def test_lights(which, color, pattern, restarted, next_):
    assert interpret_lights(which, color, pattern, restarted=restarted)["next"] == next_


def test_congestion():
    # T08: apartment_yes, many_networks_yes, evenings_yes
    t08 = {"apartment": "apartment_yes", "many_networks": "many_networks_yes", "evenings": "evenings_yes"}
    assert congestion_check(t08)["verdict"] == "likely"
    two = {"apartment": "apartment_yes", "many_networks": "many_networks_no", "evenings": "evenings_yes"}
    assert congestion_check(two)["verdict"] == "likely"
    assert congestion_check({"apartment": "apartment_yes"})["verdict"] == "unlikely"
    assert congestion_check({})["verdict"] == "unlikely"


def test_safety():
    assert safety_check({"risk": "high"}) == "warn"
    assert safety_check({"risk": "low"}) == "ok"
    assert safety_check({}) == "ok"


def test_provider_links(tmp_path):
    f = tmp_path / "providers.yaml"
    f.write_text(
        "spectrum:\n  name: Spectrum\n  outage: https://example.com/outage\n  support: http://insecure.example\n",
        encoding="utf-8",
    )
    assert provider_links("Spectrum", "outage", f) == "https://example.com/outage"
    assert provider_links("spectrum", "outage", f) == "https://example.com/outage"
    assert provider_links("Spectrum", "support", f) == FCC_BROADBAND_MAP  # not https
    assert provider_links("Spectrum", "coverage", f) == FCC_BROADBAND_MAP
    assert provider_links("Unknown ISP", "outage", f) == FCC_BROADBAND_MAP
    assert provider_links("Spectrum", "outage", tmp_path / "missing.yaml") == FCC_BROADBAND_MAP


def test_real_providers_yaml():
    import yaml

    from signal_doctor.tools.providers import PROVIDERS_YAML

    providers = yaml.safe_load(PROVIDERS_YAML.read_text(encoding="utf-8"))
    assert set(providers) == {"att_wireless", "verizon_wireless", "tmobile", "spectrum", "att_internet",
                              "xfinity", "verizon_fios", "cox", "tmobile_home"}
    for pid, info in providers.items():
        kinds = ["outage", "support"] + (["coverage"] if info["kind"] == "carrier" else [])
        for kind in kinds:
            assert provider_links(pid, kind) == info[kind] and info[kind].startswith("https://"), (pid, kind)


PLAYBOOK = {
    "title": {"en": "Wi-Fi is slow on everything", "es": "El Wi-Fi está lento en todo"},
    "steps": [{"id": "s2", "label": {"en": "restarted the internet box", "es": "reiniciamos la cajita"}}],
}


def _state(**kw):
    base = {
        "lang": "es",
        "playbook_id": "wifi_slow_all",
        "context": {"device_type": "iPhone", "provider_isp": "Spectrum"},
        "history": [{"step_id": "s1", "result": "not_fixed"}, {"step_id": "s2", "result": "not_fixed"}],
        "checks": {"speed": {"verdict": "very_slow", "mbps": 5.0}},
    }
    base.update(kw)
    return base


def test_summary_t02():
    s = make_summary(_state(), PLAYBOOK)
    assert "5 Mbps" in s["user_lang_text"] and "reinici" in s["user_lang_text"]
    assert "Resumen" in s["user_lang_text"]
    assert s["english_text"].startswith("Signal Doctor summary")
    assert "restarted the internet box" in s["english_text"]
    assert "reinici" not in s["english_text"]


def test_summary_cellular_line():
    works = make_summary(_state(context={"cell_works": True}))
    assert "Phone on cellular: works" in works["english_text"]
    assert "funciona" in works["user_lang_text"]
    down = make_summary(_state(context={"cell_works": False}))
    assert "Phone on cellular: doesn't" in down["english_text"]
    assert "cellular" not in make_summary(_state())["english_text"]


def test_near_box_accepts_every_button():
    for button in NEAR_BOX:
        near_box_check(button)


def test_summary_length_cap():
    history = [{"step_id": f"step_{i}", "result": "not_fixed"} for i in range(80)]
    s = make_summary(_state(history=history), PLAYBOOK)
    assert len(s["user_lang_text"]) <= MAX_CHARS
    assert len(s["english_text"]) <= MAX_CHARS


def test_summary_has_no_pii():
    ctx = {"device_type": "call (626) 555-0142", "provider_isp": "tia@example.com"}
    s = make_summary(_state(context=ctx))
    for text in s.values():
        assert scrub_pii(text)[1] == set()
        assert "555-0142" not in text and "tia@example.com" not in text
