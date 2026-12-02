"""Graph nodes. Every reply comes from the playbook YAML, _shared.yaml or i18n.py; the LLM never writes steps.

Each node is a plain function of the state that returns a Command (state update + next node).
Only `wait` calls interrupt(), so nothing runs twice when the graph resumes.
The router (Phase 5) and the LLM answerer (Phase 6) are injected; without them typed text gets
a friendly "use the buttons" reply, and button-only paths never call either.
"""

import os
import re
import threading
from datetime import date
from typing import Callable

import yaml
from langgraph.graph import END
from langgraph.types import Command, interrupt

from signal_doctor import buttons
from signal_doctor.i18n import t
from signal_doctor.playbooks import PLAYBOOK_DIR, load_playbooks, load_shared, load_yaml
from signal_doctor.tools.congestion import QUESTIONS as CONGESTION_QUESTIONS
from signal_doctor.tools.congestion import congestion_check
from signal_doctor.tools.lights import interpret_lights
from signal_doctor.tools.pii import scrub_pii
from signal_doctor.tools.providers import FCC_BROADBAND_MAP, PROVIDERS_YAML, provider_links
from signal_doctor.tools.safety import safety_check
from signal_doctor.tools.scope import near_box_check, scope_check
from signal_doctor.tools.speed_test import interpret_speed_test
from signal_doctor.tools.summary import make_summary

from .state import initial_state

PLAYBOOKS = load_playbooks()
SUBPROBLEM_BUTTON = {pid: btn for subs in buttons.SUBPROBLEMS.values() for btn, pid in subs.items()}  # playbook id -> its button
SHARED = load_shared()
LIGHTS = load_yaml(PLAYBOOK_DIR.parent / "lights_generic.yaml")
PROVIDERS = yaml.safe_load(PROVIDERS_YAML.read_text(encoding="utf-8"))

MAX_TURNS = 30
SESSION_LLM_CAP = 8
DAILY_LLM_CAP = int(os.environ.get("SD_DAILY_LLM_CALLS") or "300")  # blank in .env = default
MAX_SPEED_TRIES = 2
DEVICE_HOW = {"iphone": "iphone", "android": "android", "other_device": "other"}
STEP_RESULTS = {"yes": "fixed", "no": "not_fixed", "cant": "skipped"}
# Step labels that count as things to tell the provider (call script).
DID = {
    "restart": re.compile(r"restarted the (modem|router|internet box|wi-fi box|whole system)|unplugged the internet box", re.I),
    "cables": re.compile(r"cables were pushed in|power cord", re.I),
    "outage": re.compile(r"outage page", re.I),
}
TERMINAL_NODES = {"resolved": "resolved", "provider": "provider_handoff", "escalate": "escalate"}

# Typed requests we answer from canned safety text, before any router or LLM.
FACTORY_RESET = re.compile(r"factory|f[aá]brica|reset button|bot[oó]n de reset|pinhole", re.IGNORECASE)
OPEN_CASE = re.compile(
    r"\b(open|unscrew|pry|abr\w*|destap\w*|desarm\w*)\b[^.?!]{0,40}\b(case|cover|casing|carcasa|tapa)\b"
    r"|\b(unscrew|pry open|desatornill\w*|desarm\w*)\b",
    re.IGNORECASE,
)

# Feedback taps are counted, nothing else is kept.
FEEDBACK_COUNTS = {"thumbs_up": 0, "thumbs_down": 0}
_daily_lock = threading.Lock()
_daily = {"day": None, "count": 0}


def llm_available(state: dict) -> bool:
    """Both caps have room (counts nothing)."""
    with _daily_lock:
        used_today = _daily["count"] if _daily["day"] == date.today() else 0
    return state.get("llm_calls", 0) < SESSION_LLM_CAP and used_today < DAILY_LLM_CAP


def take_llm_call(state: dict) -> bool:
    """True if one more LLM call fits the session cap (8) and the global daily cap; counts it daily."""
    if state.get("llm_calls", 0) >= SESSION_LLM_CAP:
        return False
    with _daily_lock:
        today = date.today()
        if _daily["day"] != today:
            _daily.update(day=today, count=0)
        if _daily["count"] >= DAILY_LLM_CAP:
            return False
        _daily["count"] += 1
    return True


# --- text helpers ------------------------------------------------------------


def tx(obj: dict, lang: str) -> str:
    return obj.get(lang) or obj["en"]


def msg(text: str) -> dict:
    return {"type": "text", "text": text}


def provider_name(pid: str | None, lang: str, kind: str) -> str:
    if pid in PROVIDERS:
        return PROVIDERS[pid]["name"]
    return t("generic_carrier" if kind == "carrier" else "generic_isp", lang)


def billing_reply(text: str, lang: str, ctx: dict, router) -> list | None:
    """Fixed reply for a typed bill/plan/account question: the provider's support link, no LLM call."""
    if router is None or router(text, lang, False).get("playbook_id") != "billing_account":
        return None
    out = [msg(tx(SHARED["billing_question"], lang))]
    pid = next((ctx[k] for k in ("carrier", "provider_isp") if ctx.get(k) in PROVIDERS), None)
    if pid:
        out.append({"type": "links", "links": [{"label": t("link_support", lang, name=PROVIDERS[pid]["name"]),
                                                "url": provider_links(pid, "support")}]})
    return out


def fill(text: str, state: dict) -> str:
    """Fill {device} {isp} {carrier} {thing} from the context slots."""
    ctx, lang = state["context"], state["lang"]
    device = ctx.get("device_os")
    values = {
        "device": t("btn_" + device, lang) if device in ("iphone", "android") else t("generic_device", lang),
        "isp": provider_name(ctx.get("provider_isp"), lang, "isp"),
        "carrier": provider_name(ctx.get("carrier"), lang, "carrier"),
        "thing": t("btn_" + ctx["thing"], lang).lower() if ctx.get("thing") else "",
    }
    return re.sub(r"{(\w+)}", lambda m: values.get(m.group(1), m.group(0)), text)


def rotate(state: dict, key: str) -> tuple[str, dict]:
    """Next line from a rotating list in _shared.yaml (never the same one twice in a row)."""
    lines = SHARED[key]
    n = state["ack"].get(key, 0)
    return tx(lines[n % len(lines)], state["lang"]), {**state["ack"], key: n + 1}


def playbook(state: dict) -> dict:
    return PLAYBOOKS[state["playbook_id"]]


def current_step(state: dict) -> dict:
    return playbook(state)["steps"][state["step_idx"]]


def how_text(step: dict, state: dict) -> str:
    how, lang = step["how"], state["lang"]
    if "en" in how:
        return fill(tx(how, lang), state)
    device = DEVICE_HOW.get(state["context"].get("device_os"))
    if device in how:
        return fill(tx(how[device], lang), state)
    # Device not asked: show every variant with its name.
    names = {"iphone": "iPhone", "android": "Android", "other": t("btn_other_device", lang)}
    return "\n\n".join(f"{names[d]}: {fill(tx(v, lang), state)}" for d, v in how.items())


def value_of(key: str, state: dict):
    """A condition key's current value: a context slot or a check verdict."""
    if key in state["context"]:
        return state["context"][key]
    checks = state["checks"]
    if key == "speed":
        return (checks.get("speed") or {}).get("verdict")
    if key == "lights_next":
        return (checks.get("lights") or {}).get("next")
    return checks.get(key)


def matches(cond: dict, state: dict) -> bool:
    return all(value_of(k, state) in (v if isinstance(v, list) else [v]) for k, v in cond.items())


def summary_view(state: dict) -> dict:
    """make_summary wants readable names and cell_works as a bool; the graph keeps button ids."""
    ctx, lang = state["context"], state["lang"]
    view = {}
    if ctx.get("device_os"):
        view["device_type"] = t("btn_" + ctx["device_os"], lang)
    for slot in ("provider_isp", "carrier"):
        if ctx.get(slot) in PROVIDERS:
            view[slot] = PROVIDERS[ctx[slot]]["name"]
    if "cell_works" in ctx:
        view["cell_works"] = ctx["cell_works"] == "cell_works_yes"
    return {**state, "context": view}


def call_script(state: dict) -> str:
    """What to say on the phone: only the things this user actually did (skipped steps don't count)."""
    lang, parts = state["lang"], SHARED["provider_call_script"]
    labels = {s["id"]: s["label"]["en"] for s in playbook(state)["steps"] if "label" in s}
    tried = [labels.get(h["step_id"], "") for h in state["history"] if h["result"] != "skipped"]
    done = [tx(parts[key], lang) for key, pattern in DID.items() if any(pattern.search(label) for label in tried)]
    said = [tx(parts["problem"], lang)]
    if done:
        joined = done[0] if len(done) == 1 else f"{', '.join(done[:-1])} {tx(parts['and'], lang)} {done[-1]}"
        said.append(tx(parts["done"], lang).replace("{done}", joined))
    said.append(tx(parts["ask"], lang))
    return f'{tx(parts["intro"], lang)} "{" ".join(said)}"'


def wait_for(pending: dict, **update) -> Command:
    return Command(update={"pending": pending, **update}, goto="wait")


def goto_target(target: str, **update) -> Command:
    """Playbook targets: step id, playbook:<id>, provider, escalate or resolved."""
    if target in TERMINAL_NODES:
        return Command(update=update, goto=TERMINAL_NODES[target])
    if target.startswith("playbook:"):
        return Command(update={**update, "playbook_id": target.split(":", 1)[1]}, goto="select_playbook")
    return Command(update={**update, "jump_to": target}, goto="present_step")


# --- nodes -------------------------------------------------------------------


def make_nodes(router: Callable | None = None, llm: Callable | None = None) -> dict[str, Callable]:
    """router(text, lang, allow_llm) -> {"playbook_id": str | None, "method": "local" | "llm"}.
    llm(question, lang, step, playbook) -> {"text", "links"}. Both optional until Phases 5 and 6.
    """

    def start(state):
        lang = state["lang"]
        return wait_for(
            {"kind": "area", "buttons": list(buttons.AREAS), "expects": "buttons_or_text"},
            outbox=[msg(tx(SHARED["greeting"], lang))],
            status="active",
        )

    def wait(state):
        pending = state["pending"]
        value = interrupt(
            {
                "messages": state["outbox"],
                "buttons": pending.get("buttons", []),
                "expects": pending.get("expects", "buttons"),
                "step": pending.get("step"),
                "status": state["status"],
            }
        )
        update = {"outbox": None, "turns": state["turns"] + 1, "button": None, "text": None, "pii": []}
        if isinstance(value, str) and value.startswith("btn:"):
            update["button"] = value[4:]
        else:
            text, flags = scrub_pii(str(value))
            update.update(text=text, pii=sorted(flags))
        return Command(update=update, goto="dispatch")

    def dispatch(state):
        kind = state["pending"].get("kind")
        if state["button"] == buttons.START_OVER:
            # Start over keeps the LLM count, so it can't reset the session cap.
            return Command(update={**initial_state(state["lang"]), "llm_calls": state["llm_calls"]}, goto="start")
        if state["turns"] > MAX_TURNS:
            return Command(goto="escalate")
        if state["text"] is not None and kind != "speed_number":
            return Command(goto="route" if kind in ("area", "subproblem") else "answer_question")
        handler = {
            "area": "pick_problem",
            "subproblem": "pick_problem",
            "slot": "collect_context",
            "step": "await_result",
            "gate": "safety_gate",
            "feedback": "feedback",
        }.get(kind, "helper_check")
        return Command(goto=handler)

    def pick_problem(state):
        btn, lang = state["button"], state["lang"]
        if btn == buttons.SOMETHING_ELSE:
            return Command(goto="start")
        if btn in buttons.AREAS:
            subs = list(buttons.SUBPROBLEMS[btn])
            return wait_for({"kind": "subproblem", "buttons": subs, "expects": "buttons_or_text"}, area=btn)
        for subs in buttons.SUBPROBLEMS.values():
            if btn in subs:
                return Command(update={"playbook_id": subs[btn]}, goto="select_playbook")
        return wait_for(state["pending"])  # unknown button: ask again

    def canned_reply(state) -> tuple[list, list] | None:
        """Privacy and safety answers for typed text; no router or LLM needed."""
        text, lang = state["text"], state["lang"]
        if state["pii"]:
            return [msg(tx(SHARED["no_need_to_share"], lang))], []
        if FACTORY_RESET.search(text):
            safety_check({"risk": "high"})
            return [msg(tx(SHARED["factory_reset_request"], lang))], ["safety_check"]
        if OPEN_CASE.search(text):
            return [msg(tx(SHARED["open_case"], lang))], []
        return None

    def route(state):
        lang = state["lang"]
        canned = canned_reply(state)
        if canned:
            return wait_for(state["pending"], outbox=canned[0], tools_called=canned[1])
        if router is None:
            return wait_for(state["pending"], outbox=[msg(tx(SHARED["cap_reached"], lang))])
        result = router(state["text"], lang, llm_available(state))
        update = {"tools_called": ["route_problem"]}
        if result.get("method") == "llm":
            update["llm_calls"] = state["llm_calls"] + 1 if take_llm_call(state) else SESSION_LLM_CAP
        if result.get("playbook_id") in PLAYBOOKS:
            return Command(update={**update, "playbook_id": result["playbook_id"]}, goto="select_playbook")
        if result.get("suggest"):  # unsure and no LLM budget: offer the two likeliest problems as buttons
            choices = [SUBPROBLEM_BUTTON[pid] for pid in result["suggest"] if pid in SUBPROBLEM_BUTTON][:2]
            pending = {"kind": "subproblem", "buttons": choices + [buttons.SOMETHING_ELSE], "expects": "buttons_or_text"}
            return wait_for(pending, outbox=[msg(tx(SHARED["route_suggest"], lang))], **update)
        return wait_for(state["pending"], outbox=[msg(tx(SHARED["off_topic"], lang))], **update)

    def answer_question(state):
        lang = state["lang"]
        canned = canned_reply(state)
        if canned:
            return wait_for(state["pending"], outbox=canned[0], tools_called=canned[1])
        billing = billing_reply(state["text"], lang, state["context"], router)
        if billing:
            return wait_for(state["pending"], outbox=billing)
        if llm is None or not take_llm_call(state):
            return wait_for(state["pending"], outbox=[msg(tx(SHARED["cap_reached"], lang))])
        step = current_step(state) if state["playbook_id"] else None
        if step:  # the LLM sees the step as the user does: {device} etc. filled in
            step = {**step, "say": {**step["say"], lang: fill(step["say"][lang], state)}}
        pb = playbook(state) if state["playbook_id"] else None
        answer = llm(state["text"], lang, step, pb)
        outbox = [msg(answer["text"])] + ([{"type": "links", "links": answer["links"]}] if answer["links"] else [])
        return wait_for(state["pending"], outbox=outbox, llm_calls=state["llm_calls"] + 1, tools_called=["llm_answer"])

    def select_playbook(state):
        pb = playbook(state)
        return Command(
            update={
                "area": pb["area"],
                "step_idx": 0,
                "gate_ok": None,
                "outbox": [msg(fill(tx(pb["intro"], state["lang"]), state))],
                "pending": {},
            },
            goto="collect_context",
        )

    def slot_question(slot: str, state: dict, after: str | None = None, **update) -> Command:
        options = list(buttons.SLOTS[slot])
        return wait_for(
            {"kind": "slot", "slot": slot, "after": after, "buttons": options, "expects": "buttons"},
            outbox=[msg(tx(SHARED["slot_questions"][slot], state["lang"]))],
            **update,
        )

    def collect_context(state):
        pending, context = state["pending"], dict(state["context"])
        update = {}
        if pending.get("kind") == "slot":
            if state["button"] not in buttons.SLOTS[pending["slot"]]:
                return wait_for(pending)  # off-script button: ask again
            context[pending["slot"]] = state["button"]
            update = {"context": context, "button": None, "ack_next": True}
            if pending.get("after") == "provider":
                return Command(update=update, goto="provider_handoff")
        missing = [s for s in playbook(state).get("requires") or [] if s not in context]
        if missing:
            return slot_question(missing[0], state, **update)
        return Command(update=update, goto="triage")

    def triage(state):
        pb, ctx = playbook(state), state["context"]
        checks, tools = dict(state["checks"]), []
        if pb["area"] == "cell" or any(k in ctx for k in ("scope", "wired_too", "neighbors_down")):
            checks["scope_verdict"] = scope_check(
                pb["area"], ctx.get("scope"), ctx.get("wired_too"), ctx.get("neighbors_down")
            )
            tools.append("scope_check")
        if all(q in ctx for q in CONGESTION_QUESTIONS):
            checks["congestion"] = congestion_check({q: ctx[q] for q in CONGESTION_QUESTIONS})["verdict"]
            tools.append("congestion_check")
        update = {"checks": checks, "tools_called": tools}
        for rule in pb.get("triage") or []:
            if matches(rule["when"], {**state, "checks": checks}):
                return goto_target(rule["goto"], **update)
        return Command(update={**update, "step_idx": 0}, goto="present_step")

    def present_step(state):
        pb, lang = playbook(state), state["lang"]
        steps = pb["steps"]
        if state.get("jump_to"):
            i = next(n for n, s in enumerate(steps) if s["id"] == state["jump_to"])
        else:
            i = state["step_idx"]
            while i < len(steps) and "only_if" in steps[i] and not matches(steps[i]["only_if"], state):
                i += 1
        if i >= len(steps):
            return Command(update={"jump_to": None}, goto="escalate")
        step = steps[i]
        out, update = [], {"step_idx": i, "jump_to": None, "ack_next": False}
        if state["ack_next"]:
            line, update["ack"] = rotate(state, "acknowledgments")
            out.append(msg(line))
        if safety_check(step) == "warn" and state["gate_ok"] != step["id"]:
            out += [msg(fill(tx(step["warning"], lang), state)), msg(tx(SHARED["safety_gate"], lang))]
            return wait_for(
                {"kind": "gate", "buttons": list(buttons.SAFETY_GATE), "expects": "buttons"},
                outbox=out, tools_called=["safety_check"], **update,
            )
        out.append(msg(fill(tx(step["say"], lang), state)))
        if step.get("links"):
            links = [{"label": tx(link["label"], lang), "url": link["url"]} for link in step["links"]]
            out.append({"type": "links", "links": links})
        info = {"progress": [i + 1, len(steps)], "why": fill(tx(step["why"], lang), state) if "why" in step else None}
        helper = step.get("helper")
        if helper == "near_box":
            pending = {"kind": "near_box", "buttons": list(buttons.NEAR_BOX)}
        elif helper == "speed_check_guided":
            pending = {"kind": "speed_offer", "buttons": list(buttons.SPEED_OFFER)}
        elif helper == "lights":
            out.append(msg(tx(SHARED["lights_questions"]["which"], lang)))
            pending = {"kind": "lights", "question": "which", "buttons": list(buttons.LIGHT_WHICH)}
            update["lights"] = {}
        else:
            options = ["yes", "no", "how", "cant"] if step.get("how") else ["yes", "no", "cant"]
            pending = {"kind": "step", "buttons": options}
        return wait_for({**pending, "expects": "buttons_or_text", "step": info}, outbox=out, **update)

    def await_result(state):
        step, btn, lang = current_step(state), state["button"], state["lang"]
        if btn == "how" and step.get("how"):
            return wait_for(state["pending"], outbox=[msg(how_text(step, state))])
        if btn not in STEP_RESULTS:
            return wait_for(state["pending"])  # off-script button: ask again
        history = state["history"] + [{"step_id": step["id"], "result": STEP_RESULTS[btn]}]
        update = {"history": history, "button": None}
        target = (step.get("on") or {}).get(btn)
        if target:
            return goto_target(target, **update)
        if btn == "yes":
            return Command(update=update, goto="resolved")
        line, update["ack"] = rotate(state, "not_fixed" if btn == "no" else "cant_do")
        return Command(update={**update, "outbox": [msg(line)]}, goto="next_step")

    def next_step(state):
        return Command(update={"step_idx": state["step_idx"] + 1}, goto="present_step")

    def after_helper(state, verdict: str | None, **update) -> Command:
        """A helper's verdict may jump (step `on`); otherwise go on to the next step."""
        target = (current_step(state).get("on") or {}).get(verdict)
        if target:
            return goto_target(target, **update)
        return Command(update=update, goto="next_step")

    def helper_check(state):
        pending, btn, lang = state["pending"], state["button"], state["lang"]
        kind = pending.get("kind")
        if kind == "near_box":
            btn = {"yes": "near_better", "no": "near_same"}.get(btn, btn)
            if btn == "near_where":
                return wait_for(pending, outbox=[msg(tx(SHARED["where_is_box"], lang))])
            if btn not in buttons.NEAR_BOX:
                return wait_for(pending)
            verdict = near_box_check(btn)["near_box"]
            checks = {**state["checks"], "near_box": verdict}
            return after_helper(state, verdict, checks=checks, tools_called=["near_box_check"])

        if kind == "speed_offer":
            if btn != "speed_yes":
                return Command(goto="next_step")
            lines = [msg(tx(line, lang)) for line in SHARED["speed_check"]]
            return wait_for({"kind": "speed_number", "buttons": [], "expects": "text"}, outbox=lines, tries=0)

        if kind == "speed_number":
            if state["text"] is None:
                return Command(goto="next_step")  # tapped a button instead of typing the number
            result = interpret_speed_test(state["text"])
            if result["verdict"] == "unknown":
                if state["tries"] + 1 >= MAX_SPEED_TRIES:
                    return Command(update={"tools_called": ["interpret_speed_test"]}, goto="next_step")
                return wait_for(
                    pending, outbox=[msg(tx(SHARED["speed_unclear"], lang))],
                    tries=state["tries"] + 1, tools_called=["interpret_speed_test"],
                )
            checks = {**state["checks"], "speed": {"mbps": result["mbps"], "verdict": result["verdict"]}}
            return after_helper(
                state, result["verdict"], checks=checks, tools_called=["interpret_speed_test"],
                outbox=[msg(tx(SHARED["speed_result"][result["verdict"]], lang))],
            )

        if kind == "lights":
            question = pending["question"]
            options = {
                "which": buttons.LIGHT_WHICH, "color": buttons.LIGHT_COLOR,
                "pattern": buttons.LIGHT_PATTERN, "restarted": buttons.LIGHT_RESTARTED,
            }
            if btn not in options[question]:
                return wait_for(pending)
            answers = {**state["lights"], question: btn}
            order = ["which", "color", "pattern"] + (["restarted"] if answers.get("pattern") == "blinking" else [])
            remaining = [q for q in order if q not in answers]
            if remaining:
                q = remaining[0]
                return wait_for(
                    {**pending, "question": q, "buttons": list(options[q])},
                    outbox=[msg(tx(SHARED["lights_questions"][q], lang))], lights=answers,
                )
            result = interpret_lights(answers["which"], answers["color"], answers["pattern"], answers.get("restarted"))
            out = [msg(tx(LIGHTS["meanings"][result["meaning"]], lang))]
            isp = state["context"].get("provider_isp")
            if result["next"] == "light_guide" and isp in PROVIDERS:
                out += [msg(tx(LIGHTS["guide_hint"], lang)),
                        {"type": "links", "links": [{"label": t("link_support", lang, name=PROVIDERS[isp]["name"]),
                                                     "url": provider_links(isp, "support")}]}]
            lights = {
                "which": t("btn_" + answers["which"], lang), "color": t("btn_" + answers["color"], lang),
                "pattern": t("btn_" + answers["pattern"], lang), "next": result["next"],
            }
            return after_helper(
                state, result["next"], checks={**state["checks"], "lights": lights}, lights=answers,
                outbox=out, tools_called=["interpret_lights"],
            )
        return wait_for(pending)

    def safety_gate(state):
        step = current_step(state)
        if state["button"] == "safety_ok":
            return Command(update={"gate_ok": step["id"], "button": None}, goto="present_step")
        history = state["history"] + [{"step_id": step["id"], "result": "skipped"}]
        return Command(update={"history": history}, goto="escalate")

    def resolved(state):
        lang, pb = state["lang"], playbook(state)
        out = [msg(tx(SHARED["resolved"], lang)), msg(tx(pb["tip"], lang)), msg(tx(SHARED["feedback"], lang))]
        return wait_for(
            {"kind": "feedback", "buttons": list(buttons.FEEDBACK), "expects": "buttons"},
            outbox=out, status="resolved",
        )

    def feedback(state):
        if state["button"] in FEEDBACK_COUNTS:
            FEEDBACK_COUNTS[state["button"]] += 1
        return Command(goto=END)

    def provider_handoff(state):
        pb, ctx, lang = playbook(state), state["context"], state["lang"]
        if pb["area"] == "other" and not {"carrier", "provider_isp", "bill_type"} & ctx.keys():
            return slot_question("bill_type", state, after="provider")  # billing: phone or internet bill?
        if pb["area"] == "cell" or ctx.get("bill_type") == "bill_phone":
            who = "carrier"
        elif ctx.get("bill_type") == "bill_internet":
            who = "isp"
        else:
            who = "carrier" if "carrier" in ctx else "isp"
        slot = "carrier" if who == "carrier" else "provider_isp"
        if slot not in ctx:
            return slot_question(slot, state, after="provider")
        pid = ctx[slot]
        out = [msg(tx(SHARED["provider_intro"], lang))]
        if pid not in PROVIDERS:
            out += [msg(tx(SHARED["provider_fallback"], lang)),
                    {"type": "links", "links": [{"label": t("link_fcc", lang), "url": FCC_BROADBAND_MAP}]}]
        else:
            kinds = [link.split(".")[1] for link in pb.get("links") or [] if link.startswith(who + ".")]
            if state["checks"].get("scope_verdict") == "isp_outage_likely" and "outage" in kinds:
                kinds.remove("outage")
                kinds.insert(0, "outage")
            name = PROVIDERS[pid]["name"]
            links = [{"label": t("link_" + k, lang, name=name), "url": provider_links(pid, k)} for k in kinds]
            out.append({"type": "links", "links": links})
            if who == "isp" and "outage" in kinds:
                out.append(msg(call_script(state)))
        return Command(update={"outbox": out, "status": "provider", "tools_called": ["provider_links"]}, goto=END)

    def escalate(state):
        lang = state["lang"]
        if not state["playbook_id"]:
            return Command(update={"status": "ended"}, goto=END)
        pb = playbook(state)
        steps = [  # labels may use {device} etc.; fill them per language
            {**s, "label": {k: fill(v, {**state, "lang": k}) for k, v in s["label"].items()}} if "label" in s else s
            for s in pb["steps"]
        ]
        summary = make_summary(summary_view(state), {**pb, "steps": steps})
        out = [msg(tx(SHARED["escalate"], lang)), {"type": "summary", **summary}]
        return Command(update={"outbox": out, "status": "escalated", "tools_called": ["make_summary"]}, goto=END)

    return {
        "start": start, "wait": wait, "dispatch": dispatch, "pick_problem": pick_problem, "route": route,
        "answer_question": answer_question, "select_playbook": select_playbook,
        "collect_context": collect_context, "triage": triage, "present_step": present_step,
        "await_result": await_result, "next_step": next_step, "helper_check": helper_check,
        "safety_gate": safety_gate, "resolved": resolved, "feedback": feedback,
        "provider_handoff": provider_handoff, "escalate": escalate,
    }
