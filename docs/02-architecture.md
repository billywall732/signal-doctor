# Signal Doctor: architecture and repo layout

## Diagram

```mermaid
flowchart LR
  subgraph Phone["Friend's phone (browser / home-screen PWA)"]
    UI["Gradio 6 Blocks UI<br/>chat + tap buttons + EN/ES toggle"]
  end

  subgraph Space["Your PC behind a free Cloudflare Tunnel (signal.offthewall.dev, secrets in .env); later a free HF ZeroGPU Space"]
    AUTH["Shared password<br/>launch(auth=...)"]
    APP["app.py<br/>session id per browser"]
    GRAPH["LangGraph graph<br/>InMemorySaver (no disk)"]
    GUARD["scrub_pii · turn cap · daily cap"]
    TOOLS["Deterministic tools<br/>speed · lights · congestion · scope · providers · summary"]
    ROUTER["Router<br/>e5 kNN over playbook intents"]
    PB[("Playbooks YAML<br/>19 files, EN source")]
    CHROMA[("Chroma (persistent dir)<br/>FCC + curated OpenWrt passages")]
    EMB["HF embeddings<br/>intfloat/multilingual-e5-small"]
  end

  CLAUDE["Claude API<br/>claude-haiku-5-5, effort low"]
  LINKS["Provider outage pages,<br/>coverage maps, FCC Broadband Map<br/>(linked, never ingested)"]

  UI --> AUTH --> APP --> GUARD --> GRAPH
  GRAPH --> ROUTER --> EMB
  ROUTER -. low confidence .-> CLAUDE
  GRAPH --> PB
  GRAPH --> TOOLS
  GRAPH -->|"Why? / questions"| CHROMA
  CHROMA --- EMB
  GRAPH -->|"off-script questions only<br/>(daily cap, cached prefix)"| CLAUDE
  TOOLS --> LINKS

  subgraph Build["Build time (your PC)"]
    FETCH["scripts/fetch_sources.py<br/>approved open pages only"] --> INGEST["rag/ingest.py<br/>LlamaIndex: load → chunk → embed"] --> CHROMA
  end

  subgraph Warm["Later (optional)"]
    PAGES["Phase 2 fallback: static front end<br/>GitHub Pages / Cloudflare<br/>Warming up + @gradio/client"] -.-> APP
  end

  subgraph Eval["Eval (your PC, GitHub Actions later)"]
    SCEN["eval/scenarios.yaml (25)"] --> RUN["eval/run_eval.py<br/>scripted replies → graph"] --> REPORT["report.md + pass/fail"]
  end
```

### Request path (one turn)
1. Tap or text arrives with the session id.
2. `scrub_pii` redacts; flags trigger a "no need to share that" note.
3. Graph resumes from its `interrupt()` with the input.
4. Deterministic nodes decide the next step; tools run in plain Python.
5. Only two places call Claude: routing free text the embeddings can't settle, and off-script questions (with 2–4 retrieved chunks). Step text, "Why?" text and summaries come from the YAML in the user's language.
6. UI renders the message + the buttons the node asked for.

### Cost estimate (Haiku 5.5 at $0.10 in / $0.50 out per million tokens)
A button-only fix costs $0. A conversation with 3 off-script questions at ~3k input + ~200 output tokens each ≈ 9k in + 0.6k out ≈ **$0.0012**. Hitting the default cap of 300 LLM calls in a day would be roughly $0.12. One-time Spanish draft of all playbooks: a few cents.

### Why these choices
- **multilingual-e5-small** (118M params, 384-dim): runs on free CPU, matches English and Spanish questions to the same English playbook text. Needs `query: ` / `passage: ` prefixes (LlamaIndex `HuggingFaceEmbedding(query_instruction=..., text_instruction=...)`).
- **Chroma persistent dir** built on your PC (and at startup if missing), so nothing binary goes in git.
- **Hosting**: your PC behind a free Cloudflare Tunnel for now (no open ports, HTTPS from Cloudflare, Gradio bound to 127.0.0.1 only); a free Hugging Face ZeroGPU Space later, once the account is 30+ days old.
- **InMemorySaver**: conversations vanish when the session ends or the app restarts. That's the privacy feature.
- **Gradio Blocks, not ChatInterface**: you need custom buttons per step, a language toggle and a summary card.

## Repo layout (`~\code\signal-doctor`)

```
signal-doctor/
├─ app.py                       # Gradio entry point (your PC now, HF Space later)
├─ README.md                    # credits, privacy note (HF Space YAML header added at the move)
├─ requirements.txt             # pinned versions
├─ .env.example                 # ANTHROPIC_API_KEY, SD_PASSWORD, SD_DAILY_LLM_CALLS (no phone numbers, ever)
├─ .gitignore                   # .env, chroma_db/, __pycache__, .venv
├─ signal_doctor/
│  ├─ config.py                 # env, model id, caps, thresholds
│  ├─ i18n.py                   # all UI strings EN/ES
│  ├─ llm.py                    # Anthropic client wrapper (reword, classify, summary)
│  ├─ graph/
│  │  ├─ state.py               # TypedDict
│  │  ├─ nodes.py               # one function per node
│  │  ├─ build.py               # StateGraph wiring + InMemorySaver
│  │  └─ prompts.py             # system prompts (EN + ES style rules)
│  ├─ tools/
│  │  ├─ pii.py  speed_test.py  lights.py  congestion.py
│  │  ├─ scope.py  providers.py  safety.py  summary.py
│  └─ rag/
│     ├─ ingest.py              # LlamaIndex → Chroma
│     ├─ retriever.py           # retrieve()
│     └─ router.py              # e5 kNN + Haiku fallback
├─ data/
│  ├─ playbooks/                # 19 YAML files (see 03-playbooks.md)
│  ├─ providers.yaml            # outage / coverage / support URLs (verified by hand)
│  ├─ lights_generic.yaml
│  └─ sources/
│     ├─ LICENSE.md             # every file: URL, license, date fetched
│     ├─ text/                  # cleaned FCC + OpenWrt text with license header (committed)
│     └─ raw/                   # saved/downloaded HTML (gitignored)
├─ scripts/
│  ├─ fetch_sources.py          # allowlist of approved URLs only
│  └─ translate_playbooks.py    # one-time: Haiku drafts say.es / why.es, you review
├─ .github/workflows/
│  ├─ tests.yml                 # pytest on push (no API key needed)
│  └─ linkcheck.yml             # monthly: provider and device-maker links still load (status codes only)
├─ eval/
│  ├─ scenarios.yaml            # 25 scenarios (04-test-scenarios.yaml)
│  ├─ run_eval.py
│  └─ judge.py                  # Haiku judge for language + tone checks
├─ tests/
│  ├─ test_pii.py  test_tools.py  test_router.py  test_graph.py  test_i18n.py
└─ docs/                        # these design docs
```
