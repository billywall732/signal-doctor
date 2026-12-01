# Signal Doctor

Bilingual (English/Spanish) mobile chat that walks Billy's friends and family through Wi-Fi, home internet and cell fixes one step at a time. Also a portfolio piece: code quality, tests and a clear README matter. Repo: `signal-doctor` (GitHub remote added later). Hosted on Hugging Face Spaces (Gradio SDK), behind a password.

Design pack in `docs\`: read `docs\claude-code-handoff.md` (build prompt, non-negotiable rules) and the numbered docs before writing code. `docs\prototype.html` is the UX to match.

## Stack
- Python 3.12, LangGraph (InMemorySaver only), LlamaIndex + Chroma, `intfloat/multilingual-e5-small` embeddings
- Gradio 6 Blocks UI (`app.py`)
- Claude Haiku 5.5 (`claude-haiku-5-5`), fallback only: low-confidence routing and off-script questions
- pytest; GitHub Actions for tests and a 12-hour keep-warm ping

## Commands
- `py -3.12 -m venv .venv` then `.\.venv\Scripts\Activate.ps1`
- `pip install -r requirements.txt`
- `pytest`
- `python app.py`: run locally
- `python eval\run_eval.py`: eval with mocked LLM (`--live` calls the API: ask first)
- Deploy: `git push` to the HF Space remote (ask first, every time)

## Working rules
- Windows/PowerShell commands. `pathlib` everywhere; read/write files as UTF-8.
- Work phase by phase from `docs\05-build-plan.md`: `pytest` green, commit, wait for Billy's "go".
- Small commits; tests pass before each commit.
- Ask before anything that costs money, pushes (GitHub or HF), deploys, creates accounts/cloud resources, installs outside the venv, or deletes data.
- Free tiers only unless Billy approves.
- Tests never call the real Anthropic API: mock the client. Load the `claude-api` skill before writing Anthropic SDK code.
- Privacy: never store conversations or log message text. No phone numbers, personal emails, API keys or passwords anywhere in the repo.
- Steps come only from playbook YAML; the LLM never invents steps. Provider pages are linked, never fetched or scraped.
- Brand: Off the Wall (`offthewall-brand` skill).

## Where things live
- `docs\` — design pack (spec, architecture, playbooks, test scenarios, build plan, handoff, prototype)
