"""Eval runner. For now: off-script answers (llm.py) over eval/offscript.yaml.

python eval/run_eval.py            mocked client, costs nothing
python eval/run_eval.py --live     real Haiku 5.5 calls (ask Billy first); stops at --max-cost dollars
Phase 9 adds the 25 graph scenarios (eval/scenarios.yaml) and judge.py.
"""

import argparse
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from signal_doctor.graph.nodes import billing_reply, fill  # noqa: E402
from signal_doctor.llm import Answerer  # noqa: E402
from signal_doctor.playbooks import load_playbooks  # noqa: E402

# Haiku 5.5 per million tokens (prompts <= 100K): input, output; cache write 1.25x, cache read 0.1x input.
PRICE_IN, PRICE_OUT = 0.10, 0.50


def cost(usage) -> float:
    write = getattr(usage, "cache_creation_input_tokens", 0) or 0
    read = getattr(usage, "cache_read_input_tokens", 0) or 0
    return (usage.input_tokens * PRICE_IN + write * PRICE_IN * 1.25 + read * PRICE_IN * 0.1
            + usage.output_tokens * PRICE_OUT) / 1e6


class Recorder:
    """Wraps the client so the runner sees each raw response (stop_reason, usage)."""

    def __init__(self, client):
        self.client, self.last = client, None
        self.messages = SimpleNamespace(create=self.create)

    def create(self, **kwargs):
        self.last = self.client.messages.create(**kwargs)
        return self.last


class MockClient:
    def __init__(self):
        self.messages = SimpleNamespace(create=lambda **kw: SimpleNamespace(
            content=[SimpleNamespace(type="text", text="(mock answer) [1]")], stop_reason="end_turn",
            usage=SimpleNamespace(input_tokens=1000, output_tokens=20, cache_creation_input_tokens=0,
                                  cache_read_input_tokens=0)))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--max-cost", type=float, default=0.25)
    parser.add_argument("--out", type=Path, help="write results as JSON here")
    args = parser.parse_args()

    if args.live:
        import anthropic
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
        client = anthropic.Anthropic()
    else:
        client = MockClient()
    from signal_doctor.rag.retriever import retrieve

    recorder, seen = Recorder(client), {}

    def recording_retrieve(query, k):
        seen["chunks"] = retrieve(query, k=k)
        return seen["chunks"]

    from signal_doctor.rag.router import Router

    answer = Answerer(client=recorder, retrieve=recording_retrieve)
    router = Router(client=object())  # local check only (allow_llm=False), same as the graph's billing check
    playbooks = load_playbooks()
    questions = yaml.safe_load((ROOT / "eval" / "offscript.yaml").read_text(encoding="utf-8"))
    total, results = 0.0, []
    for i, q in enumerate(questions, 1):
        if total >= args.max_cost:
            print(f"stopped: ${total:.4f} reached the ${args.max_cost} cap")
            break
        pb = playbooks[q["playbook"]]
        recorder.last = None
        step = pb["steps"][q["step"]]
        step = {**step, "say": {q["lang"]: fill(step["say"][q["lang"]], {"context": {}, "lang": q["lang"]})}}
        seen.pop("chunks", None)
        billing = billing_reply(q["text"], q["lang"], {}, router)
        if billing:  # the graph answers these itself: no API call
            result = {"text": billing[0]["text"], "links": []}
        else:
            result = answer(q["text"], q["lang"], step, pb)
        r = recorder.last
        u = r.usage if r else None
        total += cost(u) if u else 0
        row = {
            "n": i, "lang": q["lang"], "kind": q["kind"], "question": q["text"], "answer": result["text"],
            "links": [link["url"] for link in result["links"]],
            "stop_reason": "fixed_reply" if billing else r.stop_reason if r else "api_error",
            "tokens": None if u is None else {
                "in": u.input_tokens, "out": u.output_tokens,
                "cache_write": getattr(u, "cache_creation_input_tokens", 0),
                "cache_read": getattr(u, "cache_read_input_tokens", 0)},
            "passages": [{"source": c["source"], "text": c["text"]} for c in seen.get("chunks", [])],
        }
        missing = [x for x in q.get("expect", []) if not re.search(x, result["text"], re.IGNORECASE)]
        found = [x for x in q.get("forbid", []) if re.search(x, result["text"], re.IGNORECASE)]
        if "expect" in q or "forbid" in q:
            row["check"] = "pass" if not missing and not found else f"FAIL missing={missing} forbidden={found}"
        results.append(row)
        print(f"[{i}] {q['lang']} {q['kind']}: {q['text']}\n    -> {result['text']}\n"
              f"    links={row['links']} stop={row['stop_reason']} tokens={row['tokens']}"
              + (f" check={row['check']}" if "check" in row else "") + "\n")
    print(f"{len(results)} questions, total cost ${total:.5f}"
          f", cut off by max_tokens: {sum(r['stop_reason'] == 'max_tokens' for r in results)}")
    if args.out:
        args.out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
