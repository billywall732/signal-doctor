"""Off-script answers (llm.py). The Anthropic client is always a fake; retrieve() is stubbed."""

import logging
from types import SimpleNamespace

import anthropic
import httpx
import pytest

from signal_doctor import llm as llm_module
from signal_doctor.graph import nodes
from signal_doctor.graph.build import Session, build_graph
from signal_doctor.llm import MODEL, SYSTEM, Answerer

CHUNKS = [
    {"text": "Email needs 1 Mbps.", "source": "fcc:broadband-speed-guide",
     "url": "https://www.fcc.gov/consumers/guides/broadband-speed-guide", "license": "Public domain", "score": 0.8},
    {"text": "Give your VoIP provider your address for 911.", "source": "fcc:wifi-calling",
     "url": "https://www.fcc.gov/consumers/guides/voip-and-911-service", "license": "Public domain", "score": 0.7},
    {"text": "More on speed.", "source": "fcc:broadband-speed-guide",
     "url": "https://www.fcc.gov/consumers/guides/broadband-speed-guide", "license": "Public domain", "score": 0.6},
]


class FakeClient:
    def __init__(self, reply="It's for 911 [2].", error=None):
        self.calls, self.reply, self.error = [], reply, error
        self.messages = SimpleNamespace(create=self.create)

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=self.reply)],
            usage=SimpleNamespace(input_tokens=900, output_tokens=40, cache_read_input_tokens=0),
        )


def make(reply="It's for 911 [2].", error=None):
    client, seen = FakeClient(reply, error), []

    def retrieve(query, k):
        seen.append(query)
        return CHUNKS[:k]

    return Answerer(client=client, retrieve=retrieve), client, seen


def test_pii_is_scrubbed_before_retrieval_and_the_call():
    answer, client, seen = make()
    answer("my password is Sunflower2024! and my email is pat@example.com, why does wifi calling want my address?", "en")
    sent = client.calls[0]["messages"][0]["content"]
    for secret in ("Sunflower2024", "pat@example.com"):
        assert secret not in sent and secret not in seen[0]


def test_call_settings_and_frozen_cached_system_prompt():
    answer, client, _ = make()
    answer("why?", "en")
    answer("¿por qué?", "es")
    first, second = client.calls
    assert first["model"] == MODEL == "claude-haiku-5-5"
    assert first["max_tokens"] == 250 and first["thinking"] == {"type": "disabled"}
    assert first["output_config"] == {"effort": "low"}
    assert first["system"] == second["system"] == SYSTEM  # frozen, no cache_control (under the cache minimum)
    assert first["messages"][0]["content"].endswith("Reply in English.")
    assert second["messages"][0]["content"].endswith("Responde en español.")


def test_answer_is_grounded_in_numbered_sources_and_the_current_step():
    answer, client, _ = make()
    pb = nodes.PLAYBOOKS["cell_wifi_calling"]
    answer("why does it want my address?", "en", pb["steps"][0], pb)
    sent = client.calls[0]["messages"][0]["content"]
    assert "[1] Email needs 1 Mbps." in sent and "[2] Give your VoIP provider" in sent
    assert pb["steps"][0]["say"]["en"] in sent and "<question>why does it want my address?</question>" in sent


def test_only_cited_sources_are_linked_and_markers_are_removed():
    answer, _, _ = make(reply="Email needs very little [1]. It's for 911 [2][3]. Made up [9].")
    result = answer("q", "en")
    assert result["text"] == "Email needs very little. It's for 911. Made up."
    assert result["links"] == [  # [1] and [3] share a page: linked once; [9] doesn't exist
        {"label": "FCC: broadband speed guide", "url": CHUNKS[0]["url"]},
        {"label": "FCC: wifi calling", "url": CHUNKS[1]["url"]},
    ]


def test_no_citation_no_links():
    answer, _, _ = make(reply="I'm not sure, try the buttons.")
    assert answer("q", "en") == {"text": "I'm not sure, try the buttons.", "links": []}


@pytest.mark.parametrize("lang", ["en", "es"])
def test_api_error_gives_the_friendly_message(lang):
    error = anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com"))
    answer, _, _ = make(error=error)
    assert answer("q", lang) == {"text": nodes.SHARED["cap_reached"][lang], "links": []}


def test_only_token_counts_are_logged(caplog):
    answer, _, _ = make()
    with caplog.at_level(logging.DEBUG, logger=llm_module.__name__):
        answer("why does wifi calling want my home address", "en")
    assert "in=900 out=40" in caplog.text
    assert "address" not in caplog.text and "911" not in caplog.text


def test_graph_shows_the_answer_with_source_links_and_stops_at_the_cap():
    answer, client, _ = make()
    session = Session(build_graph(llm=answer))
    session.start()
    for turn in ["btn:cell", "btn:cell_wifi_calling", "btn:iphone"]:
        session.send(turn)
    view = session.send("why does it want my address?")
    assert [m["type"] for m in view["messages"]] == ["text", "links"]
    assert view["messages"][0]["text"] == "It's for 911."
    assert view["messages"][1]["links"] == [{"label": "FCC: wifi calling", "url": CHUNKS[1]["url"]}]
    assert "llm_answer" in view["tools_called"]
    sent = client.calls[0]["messages"][0]["content"]
    assert "{device}" not in sent and "make sure iPhone is on Wi-Fi" in sent  # the step's slots are filled
    for _ in range(nodes.SESSION_LLM_CAP + 2):
        last = session.send("and why is that?")
    assert len(client.calls) == nodes.SESSION_LLM_CAP
    assert last["messages"][0]["text"] == nodes.SHARED["cap_reached"]["en"]


def test_prompt_forbids_facts_outside_the_passages():
    """The model's behavior is checked by the live eval; this pins the rule so a prompt edit can't drop it."""
    assert "If the sources don't say it, don't state it" in SYSTEM
    answer, client, _ = make(reply="I don't know for sure [2]. Let's go back to the step.")
    result = answer("why does wifi calling want my home address?", "en")
    assert result == {"text": "I don't know for sure. Let's go back to the step.", "links": []}
    assert client.calls[0]["system"] == SYSTEM


@pytest.mark.parametrize("lang,question,reply_start", [
    ("en", "can you lower my bill or tell me if I'm overpaying?", "That's something only your company can see"),
    ("es", "¿me pueden bajar la factura? creo que pago de más", "Eso solo lo puede ver tu compañía"),
])
def test_billing_question_gets_the_fixed_reply_and_support_link(lang, question, reply_start):
    """Typed during a step: no LLM call, no citation, the carrier's support page when known."""
    calls = []
    router = lambda text, lang, allow_llm: {"playbook_id": "billing_account", "method": "local"}  # noqa: E731
    session = Session(build_graph(router=router, llm=lambda *a: calls.append(a)), lang)
    session.start()
    for turn in ["btn:cell", "btn:cell_wifi_calling", "btn:iphone"]:
        session.send(turn)
    view = session.send(question)
    assert calls == []
    assert view["messages"][0]["text"].startswith(reply_start)
    links = [m for m in view["messages"] if m["type"] == "links"]
    assert all("fcc.gov" not in link["url"] for m in links for link in m["links"])


def test_billing_reply_links_the_known_provider():
    router = lambda text, lang, allow_llm: {"playbook_id": "billing_account"}  # noqa: E731
    out = nodes.billing_reply("my bill went up", "en", {"carrier": "tmobile"}, router)
    assert out[1]["links"][0]["url"] == nodes.provider_links("tmobile", "support")
    assert nodes.billing_reply("my bill went up", "en", {}, router)[1:] == []  # unknown provider: text only
    assert nodes.billing_reply("why?", "en", {}, lambda *a: {"playbook_id": "restart"}) is None


def test_playbook_title_search_is_merged_and_deduped():
    queries = []

    def retrieve(query, k):
        queries.append(query)
        extra = [{**CHUNKS[1], "score": 0.95}] if query.startswith("Wi-Fi") else []
        return (extra + CHUNKS)[:k]

    answer = Answerer(client=FakeClient(), retrieve=retrieve)
    pb = {**nodes.PLAYBOOKS["cell_wifi_calling"], "title": {"en": "Wi-Fi calling", "es": "Llamadas por Wi-Fi"}}
    got = answer.passages("why my address?", "en", pb)
    assert queries == ["why my address?", "Wi-Fi calling: why my address?"]
    assert [c["score"] for c in got] == [0.95, 0.8, 0.6]  # CHUNKS[1] once, at its higher score


def test_netflix_question_in_the_wifi_calling_playbook_still_finds_the_speed_guide():
    """Real index and e5 model: the playbook-title search must not crowd out an unrelated side question."""
    from signal_doctor.rag.retriever import retrieve

    answer = Answerer(client=FakeClient(), retrieve=retrieve)
    got = answer.passages("how much speed do I need for netflix?", "en", nodes.PLAYBOOKS["cell_wifi_calling"])
    assert len(got) == 4 and any(c["source"] == "fcc:broadband-speed-guide" for c in got)


@pytest.mark.parametrize("reply", [
    "I don't know for sure why it asks [2]. Let's go back to the step.",
    "I'm not sure, but email needs 1 Mbps [1]. Back to the step.",
    "No lo sé con certeza [1]. Sigamos con el paso.",
    "No tengo una fuente que lo diga [3]. Volvamos al paso.",
])
def test_dont_know_answers_get_no_links(reply):
    answer, _, _ = make(reply=reply)
    result = answer("q", "es" if reply.startswith("No") else "en")
    assert result["links"] == [] and "[" not in result["text"]


def test_prompt_only_says_dont_know_when_the_sources_dont_answer():
    assert "only when the sources don't answer the question" in SYSTEM and "Never promise anything for later" in SYSTEM
