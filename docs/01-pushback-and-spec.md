# Signal Doctor: pushback and one-page spec

Checked 2026-12-01. Working name: Signal Doctor (Spanish UI: "Doctor de Señal").

**Your decisions (Dec 1), folded in below:**
- Fixed decision tree for the playbooks. Haiku only for routing and anything off-script. LangGraph runs the flow and escalation; RAG answers open questions.
- Must-keep stack: LlamaIndex (ingest/index), LangGraph (flow + escalation), Hugging Face (multilingual embeddings + hosting), Chroma (vector DB).
- Near-free: Haiku only when the tree can't answer, prompt caching, short outputs, daily spend cap; free tiers for everything else.
- Keep the Space awake with a free GitHub Actions ping; fallback is a static front end on GitHub Pages or Cloudflare with a "warming up" state that calls the Space as its backend.
- No phone number anywhere in the app or repo. Summary = copy-to-clipboard button. Later: optional server-side "Send to Billy" (ntfy or email), contact details only in server secrets.
- Carriers: AT&T, Verizon, T-Mobile. ISPs: Spectrum, AT&T Internet, Xfinity, Verizon Fios, Cox, T-Mobile Home Internet. Link to each one's official outage/status and coverage pages only; never scrape.
- Public sources + your own playbooks only. No AT&T internal docs or tools.
- Prototype uses the Off the Wall look.
- **Dec 1 follow-up:** replies must feel like you talking them through it, not copy-paste. Never open with a speed test: start with plain questions they can answer by looking ("Is it better next to the Wi-Fi box?"). The speed check is optional, comes last, and is fully guided (open fast.com, type the one big number).

### Voice rules (apply to every playbook line and UI string)
- Talk like Billy texting a relative: warm, short, plain words ("Wi-Fi box", "internet box", not "router/modem" unless explaining).
- One action per message. Say what to do, then why in one clause if it helps.
- React to their last answer before the next step ("Okay, so it's slow even right next to it…"); rotate 4+ acknowledgments so it never repeats back to back; "That's okay, we'll skip it" when they can't do a step.
- Personalize with slots, not an LLM: `{device}` ("your iPhone"), `{carrier}`, `{isp}`, `{thing}` (what they said was slow).
- Every step that needs a tap-by-tap explanation has a `how` (per device where it differs) behind a **Show me how** button. Nothing assumes they know where a setting lives.
- Buttons: **That fixed it! · Still not working · Show me how · I can't do this one**. Typing during a step is treated as a question (no "I have a question" button).
- Progress is a small bar, not "Step 3 of 6".
- Never ask for anything they'd have to go look up unless it's optional and last.

---

## 1. Pushback and refinements

### Change these

1. **Buttons first, LLM last.** Most turns are taps (problem, device, yes/no) and canned step text, so a normal fix costs $0. Claude is called only for free-text routing the embeddings can't settle and for off-script questions.
2. **Playbooks are the product; RAG is the helper.** Steps come from your playbook YAML, walked in order by LangGraph. RAG (LlamaIndex + Chroma) is for open questions and "Why?" follow-ups. If the model wrote the steps, sooner or later it would tell your mom to factory reset the router.
3. **Spanish without runtime cost.** You write playbooks in English. A one-time build script (`scripts/translate_playbooks.py`) has Haiku draft each step's Spanish into the YAML (`say.es`), a native speaker reviews it once, and it's committed. At runtime the tree just picks `say[lang]`. Only off-script answers are generated live, in the user's language.
4. **Drop the zero-shot model (agreed).** A multilingual zero-shot model (mDeBERTa-xnli, ~280M params) is slow on a free CPU and buttons already cover ~90% of routing. Use the multilingual e5 embeddings you already load: nearest playbook by example phrases (kNN), Haiku fallback when confidence is low. Phase 2: train a **SetFit** classifier on synthetic EN/ES phrases. That's a better HF portfolio story than calling a zero-shot pipeline.
5. **Channel congestion can't be "spotted" from a web app.** A browser can't scan Wi-Fi. Turn it into a symptom check (apartment? 10+ networks in the Wi-Fi list? slow mostly evenings? 2.4 vs 5 GHz) and point to the router's own app.
6. **Outage detection has no free API.** Downdetector's terms don't allow scraping. Decide by questions (all devices? wired too? phone on cellular works? neighbors?) and then link the provider's outage page.
7. **Speed test: optional and last, never first.** Most of your family won't know how, and making it step 1 every time loops them. Diagnose with things they can see instead (better next to the box? neighbors down? lights?). Near the end of a slow-speed playbook, offer "Want to check the speed? 30 seconds, I'll walk you through it" → open fast.com → type the one big number. Skip is always fine; the result only goes into Billy's summary. Screenshot upload is Phase 2 (screenshots can show IP and account info, so redact).

### Risks to plan for

- **HF Spaces cold start.** Free CPU Spaces sleep after 48 hours idle; the first visit after that waits while it boots (often a minute or more). Plan: a scheduled GitHub Actions ping every 12 hours (inside the 48-hour window; hits a public URL, no secrets). Fallback (Phase 2): static front end on GitHub Pages/Cloudflare that shows "Warming up…" and calls the Space through `@gradio/client`.
- **HF free account limits.** Some new free accounts report limits on CPU Basic Spaces. Create the empty Space first (Phase 0) before you build anything.
- **Public Space = public code.** Fine for a portfolio. Keep the Claude key and the shared password in Space secrets. Add a per-session turn cap and a daily request cap so a leaked password can't run up your bill, and set a monthly spend limit in the Claude Console.
- **Licenses.** FCC pages are federal works (public domain under 17 U.S.C. § 105; skip any third-party images). OpenWrt wiki is CC BY-SA 4.0. Arch Wiki is GNU FDL 1.3+. Both share-alike: fine to retrieve and quote short passages with attribution and a link; credit in the README and show a source link under any answer that used them.
- **Fit of sources.** OpenWrt and Arch Wiki are written for Linux admins. Ingest only a curated handful (Wi-Fi channels, 2.4 vs 5 GHz, bufferbloat, mesh basics) and always rewrite for non-technical readers. Your own playbooks + FCC guides carry the app.
- **Spanish quality.** Have a native-speaking family member review the 19 playbooks' Spanish output once. Machine-perfect but stiff Spanish is the most likely complaint.

### Add these (small, high value)

- **"It's fixed!" / "Still broken" counter** (aggregate counts per playbook only, no text) so you learn which playbooks work.
- **"I can't do this step" button** on every step (can't find the router, landlord controls it) that skips or escalates, instead of a dead end.
- **Landlord / building Wi-Fi** branch: many friends don't control the router.
- **Add to Home Screen** (Gradio `launch(pwa=True)`) so it feels like an app.
- **Big tap targets and large text** setting for older relatives.

### Cut from MVP

pgvector/Supabase, screenshot reading, voice, static front end on GitHub Pages (Phase 2 fallback), "Send to Billy" via ntfy/email (Phase 3), brand-specific light charts, more languages, accounts/history.

### Cost design (target: under $1/month)
- Tree steps, buttons, speed/lights/outage tools, summaries: no LLM, $0.
- Router: e5 kNN first (free, local). Haiku only below the confidence threshold, `max_tokens` ~60, structured output.
- Off-script answers: Haiku 5.5, effort `low`, `max_tokens` ~250, 2–4 retrieved chunks.
- Prompt caching: one frozen system prompt (rules + playbook catalog) marked `cache_control`, byte-identical every call; volatile parts (question, chunks) after it. Log `usage.cache_read_input_tokens`; if the prefix is under the model's minimum cacheable size it silently won't cache, which is fine at this volume.
- Caps: 8 LLM calls per session; daily global cap `SD_DAILY_LLM_CALLS` (default 300) with an in-memory date-keyed counter. When hit, buttons keep working and typed questions get "I can't answer typed questions right now. Try the buttons, or copy the summary and text Billy." Also set a monthly spend limit in the Claude Console.

### Privacy and safety rules (enforced in code, not just the prompt)

- No conversation storage: in-memory LangGraph checkpointer per browser session; Gradio flagging off; analytics off (`GRADIO_ANALYTICS_ENABLED=False`); app logs record events and playbook ids only, never message text.
- PII scrubber runs on every user message before the LLM: redacts things that look like street addresses, account/phone/card numbers, emails, and "password is …". If found, the bot says "No need to share that with me" (in the user's language).
- The bot never asks for addresses, account numbers or any password (Wi-Fi or router admin). Steps that need the router app say "open your router's app and sign in" without asking for credentials.
- Steps tagged `risk: high` (factory reset, firmware update, changing router settings) pass a safety gate: warning + "text Billy or your provider first" + explicit "I understand" before showing. No hardware-opening advice, ever.
- Billing, plan, account, or contract → "Please contact your provider" + support link.
- Claude API calls are processed by Anthropic; say so in the README and link Anthropic's privacy policy.

---

## 2. One-page spec

**Who:** Billy's non-technical friends and family, on phones, often frustrated, English or Spanish.
**Job:** Fix common Wi-Fi, home internet and cell problems one short step at a time; if not fixed, hand Billy a clear summary.
**Not doing:** remote control of devices, account changes, billing, storing chats, anything that needs a password.

### User flow (both languages)

| # | Screen | English | Español |
|---|---|---|---|
| 0 | Gate | "Family password" | "Contraseña familiar" |
| 1 | Language | "English / Español" (auto-picked from the browser, switchable any time) | same |
| 2 | Pick problem | "What's going on?" → Wi-Fi · Home internet · Cell phone · Something else (type it) | "¿Qué está pasando?" → Wi-Fi · Internet de la casa · Celular · Otra cosa (escríbela) |
| 3 | Narrow it | e.g. Wi-Fi: Slow · Not working at all · One device can't connect · Weak in some rooms · Keeps dropping | Lento · No funciona · Un aparato no se conecta · Señal débil en algunos cuartos · Se cae a cada rato |
| 4 | Quick context (only what the playbook needs) | "Is it slow on everything, or just one phone or computer?" · "What's acting slow?" videos / websites / video calls / everything · "What phone?" · "Who's your internet company?" | "¿Está lento en todo o solo en uno?" · "¿Qué es lo que está lento?" · "¿Qué teléfono?" · "¿Qué compañía de internet?" |
| 5 | Step message | A short reaction to their last answer, then one step in 1–2 sentences with `{device}`/`{thing}` filled in, optional "Why?", progress bar → **That fixed it! / Still not working / Show me how / I can't do this one** (typing = a question) | **¡Ya se arregló! / Sigue igual / ¿Cómo se hace? / No puedo hacer esto** |
| 6 | Helper checks (inline, plain questions) | "Take your phone next to the Wi-Fi box. Better there?" · outage questions · lights: which light, color, blinking · **last and optional:** guided speed check (fast.com, type the big number) | "Lleva tu celular junto a la cajita. ¿Mejor ahí?" · preguntas de falla · luces · **al final y opcional:** prueba de velocidad guiada |
| 7a | Fixed | "Nice, you fixed it! 🎉" + one tip to prevent it + 👍/👎 | "¡Listo, lo arreglaste! 🎉" + consejo |
| 7b | Provider | "This looks like an outage / account issue on their side." + outage page / support link | "Parece un problema de tu compañía." + enlace |
| 7c | Escalate | Summary card: what's wrong, what we tried, results → **Copy summary** ("Paste it into your text with Billy"). Below it, a collapsed English copy for Billy, also copyable. No phone number anywhere. | Resumen en español + copia en inglés para Billy, con botón **Copiar** |

**Example script, Wi-Fi slow (EN):** "Slow Wi-Fi is so annoying. Let's figure out what's going on. Is it slow on everything, or just one phone or computer?" → "Everything" → "What's acting slow?" → "Videos keep freezing" → "Quick check first: take your phone into the same room as your Wi-Fi box and try the video again. Is it better in there?" → "Still slow there too" → "Okay, so it's slow even right next to it. Time to give your internet box a fresh start: unplug its power cord, count to 30, and plug it back in." [Show me how] → "Still not working" → "No worries, that one doesn't always do it. Is anyone streaming or downloading something big right now?…" → … → "One more thing, totally optional: want to check the speed? I'll walk you through it."

**Mismo guion (ES):** "El Wi-Fi lento desespera. Vamos a ver qué está pasando. ¿Está lento en todo, o solo en un teléfono o computadora?" → "En todo" → "¿Qué es lo que está lento?" → "Los videos se congelan" → "Primero una prueba rápida: lleva tu celular al mismo cuarto donde está la cajita del Wi-Fi y vuelve a probar el video. ¿Funciona mejor ahí?" → "Igual de lento ahí" → "Bueno, entonces está lento aun junto a ella. Vamos a reiniciar la cajita: desconecta su cable de corriente, cuenta hasta 30 y vuelve a conectarlo." [¿Cómo se hace?] → "Sigue igual" → "No te preocupes, eso no siempre funciona. ¿Alguien está viendo películas o descargando algo grande?…" → … → "Una cosa más, y es opcional: ¿revisamos la velocidad? Yo te guío."

### LangGraph state machine

**State** (`TypedDict`, lives only in memory for the session):

```
lang: "en" | "es"
area: "wifi" | "internet" | "cell" | "other" | None
playbook_id: str | None
context: {device_os, device_type, provider_isp, carrier, router_brand, scope}   # scope: one_device | all_devices | wired_too
step_idx: int
history: list[{step_id, result}]          # result: fixed | not_fixed | skipped | question
checks: {speed: {...}, lights: {...}, outage: verdict, congestion: verdict}
turns: int
status: "active" | "resolved" | "provider" | "escalated" | "ended"
pending_input: str | None                 # what interrupt() is waiting for
```

**Nodes and transitions**

| Node | Does | Goes to |
|---|---|---|
| `start` | Detect language (browser header, then first message), greet | `pick_problem` |
| `pick_problem` | `interrupt()` for area + sub-problem buttons, or free text | button → `select_playbook`; text → `route` |
| `route` | PII scrub → e5 kNN over playbook intents; if top score < threshold, Haiku classifies (structured output) | `select_playbook`; billing/account → `provider_handoff`; off-topic → `pick_problem` |
| `select_playbook` | Load YAML; list missing `requires` slots | `collect_context` or `triage` |
| `collect_context` | `interrupt()` one missing slot at a time (buttons) | loop until filled → `triage` |
| `triage` | `scope_check` + `outage_check` tools; may switch playbook (e.g. "slow Wi-Fi" but wired is slow too → internet playbook) | `present_step`, `provider_handoff` (likely outage) |
| `present_step` | Take next step from YAML and show `say[lang]` (no LLM); if `risk: high` → `safety_gate` | `await_result` |
| `safety_gate` | Warning + "text Billy first" + "I understand / Skip" | `await_result` or `escalate` |
| `await_result` | `interrupt()` for Yes / No / Can't / Question / helper input | Yes → `resolved`; No/Can't → `next_step`; Question → `answer_question`; helper input → `helper_check` |
| `helper_check` | Runs speed / lights / congestion tools, writes `checks`, may jump to a branch step | `present_step` |
| `answer_question` | "Why?" shows the step's canned `why[lang]` (free). Typed questions → RAG (playbook + open sources) + Haiku answer in `lang` with source links. Then repeats the current step | `await_result` |
| `next_step` | `step_idx += 1`; out of steps or `turns > cap` or playbook `escalate_if` true | `present_step` or `escalate` |
| `resolved` | Congrats + prevent-it tip + 👍/👎 counter | END |
| `provider_handoff` | Outage page / coverage map / support link from `providers.yaml`, plain-language script for the call | `escalate` (optional) or END |
| `escalate` | `make_summary` in `lang` + English copy | END |

Guards everywhere: PII scrub on every input, turn cap (default 30), "Start over" resets state.

### Tool list (plain Python functions called by nodes; no LLM tool-calling in MVP)

| Tool | Input → Output |
|---|---|
| `scrub_pii(text)` | → redacted text + flags (address, account, password, email, phone, card) |
| `route_problem(text, lang)` | → `{area, playbook_id, confidence, method: knn|llm}` |
| `retrieve(query, lang, area, k=4)` | → chunks with `source`, `url`, `license` (LlamaIndex + Chroma) |
| `interpret_speed_test(down, plan_mbps=None)` | one number from fast.com (the big one) → verdict (`good`, `ok`, `slow`, `very_slow`) + plain explanation keys; only reached through the optional guided check |
| `near_box_check(answer)` | "better next to the Wi-Fi box" → coverage branch (placement/mesh); "slow there too" → restart branch |
| `interpret_lights(color, pattern, which_light, brand=None)` | → generic meaning + next step id (never brand claims) |
| `congestion_check(answers)` | → `likely` / `unlikely` + suggestion |
| `scope_check(answers)` | → `single_device` / `home_wifi` / `home_equipment` / `isp_outage_likely` / `cell_network` |
| `provider_links(name, kind)` | → official URL from `providers.yaml` (outage/status, coverage, support) for AT&T, Verizon, T-Mobile, Spectrum, AT&T Internet, Xfinity, Verizon Fios, Cox, T-Mobile Home Internet; FCC National Broadband Map fallback; never scraped |
| `safety_check(step)` | → `ok` / `warn` (from the step's `risk` tag) |
| `make_summary(state)` | → `{user_lang_text, english_text}` (≤ 600 chars each), from templates, no LLM |
| `llm_answer(question, lang, step, snippets)` | → off-script answer via Claude Haiku 5.5, effort `low`, ≤ 250 tokens, cached system prefix, counts toward caps |
| `llm_route(text)` | → `{area, playbook_id}` via Haiku structured output when kNN confidence is low |
