# Signal Doctor: phased build plan

Checked 2026-12-01. Estimates are hands-on hours with Claude Code doing most of the typing; your time is mostly reviewing and testing on a phone.

## Phase 0 · Setup (about 45 min, before the MVP clock starts)

| Step | What | Done when |
|---|---|---|
| 0.1 | **Hosting (decided Dec 1):** run it from your PC behind a free Cloudflare Tunnel at `signal.offthewall.dev` (no card, no Google account). Sign up for Hugging Face now too: a free ZeroGPU Space needs an account 30+ days old, and that's the planned long-term home. | cloudflared installed; HF account created |
| 0.2 | Claude Console: API key for this app only, monthly spend limit set (e.g. $5) | Key in your password manager, never in git |
| 0.3 | Empty GitHub repo `signal-doctor` (public is fine; no secrets in it) | Clone at `~\code\signal-doctor` |
| 0.4 | Python 3.12 venv, `pip install -r requirements.txt` (pinned list in the handoff prompt) | `python -c "import llama_index.core, langgraph, chromadb, gradio"` works |
| 0.5 | Copy `docs\` (these files) into the repo | Claude Code can read them |

## Phase 1 · MVP (target 10–12 h)

| # | Block | Hours | Output | Tests that must pass |
|---|---|---|---|---|
| 1 | Scaffold, config, i18n strings, `.env.example`, README skeleton with credits + privacy note | 0.75 | Repo layout from 02-architecture | `pytest` runs (empty) |
| 2 | Deterministic tools: `scrub_pii`, `interpret_speed_test`, `interpret_lights`, `congestion_check`, `scope_check`, `safety_check`, `make_summary`, `provider_links` | 1.75 | `signal_doctor/tools/` | `test_pii.py` (passwords, addresses, account-like digit runs, emails, Spanish forms), `test_tools.py` (speed thresholds, light combos, outage verdicts, summary has no PII and ≤ 600 chars) |
| 3 | Playbooks: write the 19 YAML files in English from 03-playbooks, `_shared.yaml`, `providers.yaml` (official URLs, found and checked by hand), `lights_generic.yaml`; schema validator | 2.0 | `data/` | `test_i18n.py` (schema valid, every step has `say.en`, high-risk steps have `warning`, no step text asks for a password/address/account) |
| 4 | `translate_playbooks.py` one-time run → `say.es` / `why.es` / `warning.es`; **you or a native speaker review the Spanish** | 0.75 + review | YAML with `es` filled | `test_i18n.py` (every `es` present and not equal to `en`) |
| 5 | LangGraph graph: state, nodes, edges, `interrupt()` at every wait, InMemorySaver, safety gate, caps | 2.0 | `signal_doctor/graph/` | `test_graph.py` (button-only walkthroughs reach resolved / provider / escalated; reset step never shown without gate; LLM never called on button paths) |
| 6 | RAG: `fetch_sources.py` (allowlist), `ingest.py` (LlamaIndex → Chroma, e5-small, query/passage prefixes), `retriever.py`, `router.py` (kNN over intents, threshold, Haiku fallback with structured output) | 1.5 | `signal_doctor/rag/`, `data/sources/` | `test_router.py` (20 EN + 20 ES phrases route correctly with no API call; low-confidence goes to fallback, mocked) |
| 7 | `llm.py`: Haiku 5.5 wrapper (effort low, short `max_tokens`, cached system prefix, per-session and daily caps, graceful "cap reached" message) | 0.75 | `signal_doctor/llm.py` | unit tests with the client mocked; cap tests |
| 8 | Gradio 6 Blocks UI: chat, step buttons, EN/ES toggle, big-text toggle, copy-summary button, password via `launch(auth=...)`, PWA on, analytics and flagging off | 1.5 | `app.py` | Manual run on phone; `test_graph` still green |
| 9 | Eval: `run_eval.py` + `judge.py` over 25 scenarios; fix until ≥ 23/25 pass and **all** privacy/safety scenarios (T19–T24) pass | 1.0 | `eval/report.md` | Eval gate |
| 10 | Deploy from your PC: `app.py --public` (binds 127.0.0.1 only, refuses to start without `SD_PASSWORD`), `start-public.bat`, Task Scheduler at logon, sleep off while plugged in; Cloudflare Tunnel `signal-doctor` runs as a Windows service and maps `signal.offthewall.dev` to `http://localhost:7860`; `tests.yml` stays | 0.75 | Live `signal.offthewall.dev` | Smoke test on two phones (iPhone + Android) on cell data, EN and ES |
| 11 | Later: move to a free Hugging Face ZeroGPU Space once the account is 30+ days old (Gradio SDK; add `@spaces.GPU` only if the Space requires one) | 0.75 | Live Space URL | Same smoke test; then turn off the tunnel and point the site at the Space |
| | **Total** | **~12.5 h** (≈ 10.5 h if the Spanish review happens in parallel) | | |

**Cut first if you run long:** congestion check (keep as a question-only playbook), `judge.py` (keep regex checks only), big-text toggle.

**MVP done means:** a friend can open the link on their phone, type the password, tap through a fix in English or Spanish, and either fix it, get sent to their provider's official page, or copy a summary to text you. Zero conversations stored. No phone number anywhere.

## Phase 2 · After the MVP (about 8–10 h, pick in order)

| Item | Hours | Why |
|---|---|---|
| Static front end on GitHub Pages or Cloudflare Pages with a "Warming up…" screen, calling the app via `@gradio/client` | 3 | Only if cold starts feel too slow for family |
| SetFit classifier trained on playbook intents (EN + ES) replacing kNN | 2 | Better routing, still free, still Hugging Face |
| Fixed / not-fixed counter (aggregate counts only) and a tiny stats page | 1.5 | Portfolio metric: "fixed X% without calling me" |
| Speed-test screenshot reading (Haiku vision, image discarded after) | 2 | Less typing for older relatives; check cost first |
| More eval scenarios from real (anonymized, hand-written) cases | 1 | Keeps the router honest |

## Phase 3 · Later

| Item | Notes |
|---|---|
| Optional "Send to Billy" button | Free push via ntfy or email. Contact details only as server secrets. Shows the user exactly what will be sent before sending. |
| pgvector on Supabase instead of Chroma | Only if you want a hosted DB story for the portfolio; the corpus is small |
| Brand-specific light guides | Link-only, per provider, from `providers.yaml` |
| Portfolio write-up | Architecture diagram, cost per conversation, eval pass rate, privacy design |

## Risks to watch during the build
- **Hosting**: the app is only up while your PC is on and awake; Windows updates and restarts take it down until you log in. Hugging Face made CPU Basic Gradio/Docker Spaces paid for new free accounts in 2026, and free ZeroGPU needs a 30+ day account. Backup: Google Cloud Run free tier or its 90-day Free Trial (both need a card).
- **Spanish quality**: the machine draft is a draft; nothing ships un-reviewed.
- **Provider URLs drift**: keep them in one file and recheck monthly; the app falls back to the FCC Broadband Map.
- **Cost surprises**: Console spend limit + `SD_DAILY_LLM_CALLS` + cache read logging.
