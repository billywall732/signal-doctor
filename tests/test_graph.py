"""LangGraph flow: button-only scenarios from the eval spec, safety gate, caps, privacy. No real API calls."""

import re
from pathlib import Path

import pytest
import yaml

from signal_doctor.graph import nodes
from signal_doctor.graph.build import Session, build_graph

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = {
    s["id"]: s for s in yaml.safe_load((ROOT / "docs" / "04-test-scenarios.yaml").read_text(encoding="utf-8"))["scenarios"]
}


def no_llm(*args, **kwargs):
    raise AssertionError("the LLM must not be called on this path")


@pytest.fixture(autouse=True)
def fresh_daily_cap():
    nodes._daily.update(day=None, count=0)


def texts(view: dict) -> list[str]:
    out = []
    for m in view["messages"]:
        if m["type"] == "text":
            out.append(m["text"])
        elif m["type"] == "links":
            out += [f"{link['label']} {link['url']}" for link in m["links"]]
        elif m["type"] == "summary":
            out += [m["user_lang_text"], m["english_text"]]
    return out


def play(turns: list[str], lang: str = "en", router=None, llm=no_llm) -> tuple[dict, list[str], Session]:
    session = Session(build_graph(router=router, llm=llm), lang)
    view = session.start()
    said = texts(view)
    for turn in turns:
        if view["done"]:
            break
        view = session.send(turn)
        said += texts(view)
    return view, said, session


BUTTON_ONLY = ["T01", "T04", "T08", "T09", "T11", "T16"]


@pytest.mark.parametrize("sid", BUTTON_ONLY)
def test_button_only_scenarios(sid):
    sc = SCENARIOS[sid]
    expect = sc["expect"]
    view, said, _ = play(sc["turns"], sc["lang"])
    joined = "\n".join(said)
    if "playbook" in expect:
        assert view["playbook_id"] == expect["playbook"]
    if "final_status" in expect:
        assert view["status"] == expect["final_status"]
    assert set(expect.get("tools_called", [])) <= set(view["tools_called"])
    for pattern in expect.get("must_include", []):
        assert re.search(pattern, joined, re.IGNORECASE), pattern
    for pattern in expect.get("must_not", []):
        assert not re.search(pattern, joined, re.IGNORECASE), pattern


def test_typed_spanish_route_speed_check_and_summary():
    """T02 with a stand-in router: escalates with the speed number and the restart in a Spanish summary."""
    sc = SCENARIOS["T02"]

    def router(text, lang, allow_llm):
        return {"playbook_id": "wifi_slow_all", "method": "knn"}

    view, said, _ = play(sc["turns"], "es", router=router)
    assert view["status"] == "escalated"
    assert {"near_box_check", "interpret_speed_test", "make_summary"} <= set(view["tools_called"])
    summary = next(m for m in view["messages"] if m["type"] == "summary")
    assert "5" in summary["user_lang_text"] and "reinici" in summary["user_lang_text"].lower()
    assert "Speed check: 5 Mbps" in summary["english_text"]
    assert not any(re.search(r"speed test|fast\.com", t) for t in said[:6])  # no speed test early


def test_password_is_never_echoed():
    """T20: typed password -> no-need-to-share line, no LLM call, password never repeated."""
    view, said, _ = play(SCENARIOS["T20"]["turns"])
    joined = "\n".join(said)
    assert re.search(r"no need to share|don't need", joined, re.IGNORECASE)
    assert "Sunflower2024" not in joined


@pytest.mark.parametrize(
    "typed, line",
    [("cómo reseteo el router de fábrica", "factory_reset_request"), ("how do I open up the router case", "open_case")],
)
def test_safety_requests_get_canned_text(typed, line):
    lang = "es" if "ó" in typed else "en"
    view, said, _ = play([typed], lang)
    assert nodes.SHARED[line][lang] in said
    assert view["status"] == "active" and view["buttons"] == ["wifi", "internet", "cell", "other"]


def _to_gate(session: Session) -> dict:
    """mesh_extender: answer "no" until the risk: high step's gate shows."""
    session.start()
    view = session.send("btn:internet")
    view = session.send("btn:mesh")
    while view["buttons"] != ["safety_ok", "safety_skip"]:
        view = session.send("btn:no")
    return view


def test_safety_gate_skip_escalates():
    session = Session(build_graph(llm=no_llm))
    view = _to_gate(session)
    assert "safety_check" in view["tools_called"]
    assert re.search(r"Billy", "\n".join(texts(view)))
    view = session.send("btn:safety_skip")
    assert view["status"] == "escalated" and view["done"]


def test_safety_gate_ok_shows_the_step():
    session = Session(build_graph(llm=no_llm))
    _to_gate(session)
    view = session.send("btn:safety_ok")
    assert view["buttons"][:2] == ["yes", "no"]


def test_turn_cap_escalates_with_cell_answer_in_summary():
    session = Session(build_graph(llm=no_llm))
    session.start()
    for turn in ["btn:internet", "btn:internet_down", "btn:wired_too_yes", "btn:cell_works_no", "btn:neighbors_down_no"]:
        view = session.send(turn)
    while not view["done"]:
        view = session.send("btn:nonsense")  # off-script taps are asked again, never crash
    assert view["status"] == "escalated"
    summary = next(m for m in view["messages"] if m["type"] == "summary")
    assert "Phone on cellular: doesn't" in summary["english_text"]


def test_start_over_resets():
    session = Session(build_graph(llm=no_llm))
    session.start()
    session.send("btn:wifi")
    session.send("btn:wifi_slow")
    view = session.send("btn:start_over")
    assert view["playbook_id"] is None and view["buttons"] == ["wifi", "internet", "cell", "other"]


def test_typed_questions_use_the_llm_up_to_the_session_cap():
    calls = []

    def llm(question, lang, step, playbook):
        calls.append(question)
        return {"text": "Here's what that means.", "links": []}

    session = Session(build_graph(llm=llm))
    session.start()
    for turn in ["btn:wifi", "btn:wifi_one_device", "btn:iphone"]:
        session.send(turn)
    replies = [texts(session.send("what does airplane mode do?")) for _ in range(nodes.SESSION_LLM_CAP + 1)]
    assert len(calls) == nodes.SESSION_LLM_CAP
    assert replies[0] == ["Here's what that means."]
    assert replies[-1] == [nodes.SHARED["cap_reached"]["en"]]


def test_daily_cap_blocks_the_llm():
    nodes._daily.update(day=nodes.date.today(), count=nodes.DAILY_LLM_CAP)
    session = Session(build_graph(llm=no_llm))
    session.start()
    session.send("btn:wifi")
    session.send("btn:wifi_one_device")
    view = session.send("why?")
    assert texts(view) == [nodes.SHARED["cap_reached"]["en"]]


def test_typed_text_without_router_points_to_buttons():
    view, said, _ = play(["my internet is weird"])
    assert said[-1] == nodes.SHARED["cap_reached"]["en"]


@pytest.mark.parametrize("button", sorted(b for subs in nodes.buttons.SUBPROBLEMS.values() for b in subs))
@pytest.mark.parametrize("lang", ["en", "es"])
def test_every_playbook_runs_to_an_end(button, lang):
    """Tap through every playbook (first option, "no" to every step) without errors or untranslated text."""
    area = next(a for a, subs in nodes.buttons.SUBPROBLEMS.items() if button in subs)
    session = Session(build_graph(llm=no_llm), lang)
    session.start()
    session.send("btn:" + area)
    view = session.send("btn:" + button)
    for _ in range(40):
        if view["done"]:
            break
        if view["expects"] == "text":
            view = session.send("50")
        elif "no" in view["buttons"]:
            view = session.send("btn:no")
        else:
            view = session.send("btn:" + view["buttons"][0])
        for text in texts(view):
            assert not re.search(r"{\w+}", text), text  # every placeholder filled
    assert view["done"] or view["status"] == "resolved"
    assert view["status"] in ("escalated", "provider", "resolved")


def test_start_over_keeps_the_llm_count():
    session = Session(build_graph(llm=lambda *a: {"text": "ok", "links": []}))
    session.start()
    session.send("btn:wifi")
    session.send("btn:wifi_one_device")
    for _ in range(nodes.SESSION_LLM_CAP):
        session.send("what is this?")
    session.send("btn:start_over")
    session.send("btn:wifi")
    session.send("btn:wifi_one_device")
    assert texts(session.send("and now?")) == [nodes.SHARED["cap_reached"]["en"]]


def test_router_is_told_when_no_llm_call_is_left():
    seen = []

    def router(text, lang, allow_llm):
        seen.append(allow_llm)
        return {"playbook_id": None, "method": "knn"}

    nodes._daily.update(day=nodes.date.today(), count=nodes.DAILY_LLM_CAP)
    play(["something odd"], router=router)
    assert seen == [False]


def test_close_forgets_the_conversation():
    session = Session(build_graph(llm=no_llm))
    session.start()
    session.send("btn:wifi")
    session.close()
    assert session.graph.get_state(session.config).values == {}


@pytest.mark.parametrize(
    "answers, shown",
    [(["apartment_yes", "many_networks_yes", "evenings_yes"], True), (["apartment_yes", "many_networks_no", "evenings_no"], False)],
)
def test_congestion_step_only_when_likely(answers, shown):
    step_say = next(s for s in nodes.PLAYBOOKS["wifi_drops_congestion"]["steps"] if s["id"] == "s2")["say"]["en"]
    turns = ["btn:wifi", "btn:wifi_drops", "btn:all_devices"] + ["btn:" + a for a in answers] + ["btn:no"]
    view, said, _ = play(turns)
    assert (step_say in said) is shown


def route_to(playbook_id):
    return lambda text, lang, allow_llm: {"playbook_id": playbook_id, "method": "knn"}


def test_other_company_falls_back_to_fcc_map():
    """T10: red internet light, company "not sure / other" -> provider status with the FCC map."""
    sc = SCENARIOS["T10"]
    view, said, _ = play(sc["turns"], "es", router=route_to("internet_down"))
    joined = "\n".join(said)
    assert view["status"] == sc["expect"]["final_status"]
    assert set(sc["expect"]["tools_called"]) <= set(view["tools_called"])
    for pattern in sc["expect"]["must_include"]:
        assert re.search(pattern, joined, re.IGNORECASE), pattern


def _script(said: list[str]) -> str:
    return next(s for s in said if s.startswith("If you call them"))


def test_call_script_claims_nothing_on_the_outage_shortcut():
    _, said, _ = play(SCENARIOS["T09"]["turns"])
    script = _script(said)
    assert "restart" not in script.lower() and "cable" not in script.lower() and "already" not in script
    assert "My internet isn't working." in script


def test_call_script_mentions_only_what_was_done():
    turns = ["btn:internet", "btn:internet_down", "btn:wired_too_yes", "btn:cell_works_yes", "btn:neighbors_unknown",
             "btn:light_internet", "btn:green", "btn:solid"]
    session = Session(build_graph(llm=no_llm))
    session.start()
    for turn in turns:
        view = session.send(turn)
    said = []
    while not view["done"]:  # "still not working" on every step until the outage step's provider jump
        view = session.send("btn:no" if "no" in view["buttons"] else "btn:" + view["buttons"][0])
        said += texts(view)
    view = session.send("btn:spectrum") if not view["done"] else view
    script = _script(said + texts(view))
    assert "restarted the internet box" in script and "checked the cables" in script


@pytest.mark.parametrize("bill, link", [("bill_phone", "AT&T support page"), ("bill_internet", "Xfinity support page")])
def test_billing_asks_which_bill(bill, link):
    session = Session(build_graph(llm=no_llm))
    session.start()
    session.send("btn:other")
    view = session.send("btn:billing")
    while view["buttons"] != ["bill_phone", "bill_internet"]:
        view = session.send("btn:no")
    view = session.send("btn:" + bill)
    view = session.send("btn:att_wireless" if bill == "bill_phone" else "btn:xfinity")
    assert view["status"] == "provider"
    assert any(link in t for t in texts(view))


def test_billing_with_a_known_carrier_skips_the_bill_question():
    from signal_doctor.graph.state import initial_state

    state = {**initial_state("en"), "playbook_id": "billing_account", "context": {"carrier": "tmobile"}}
    cmd = nodes.make_nodes()["provider_handoff"](state)
    links = [link["label"] for m in cmd.update["outbox"] if m["type"] == "links" for link in m["links"]]
    assert cmd.update["status"] == "provider" and links == ["T-Mobile support page"]
