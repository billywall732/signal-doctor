# Signal Doctor: playbook outlines (19)

You write these in English. The app answers in Spanish when needed. Each becomes one YAML file in `data/playbooks/`.

## File format

```yaml
id: wifi_slow_all
area: wifi
title: {en: "Wi-Fi is slow on everything", es: "El Wi-Fi está lento en todo"}
# Every say / why / warning is {en, es}. You write en; translate_playbooks.py drafts es once; a native speaker reviews.
intents:            # example phrases for the router (add 5–10 per language)
  en: ["wifi is slow", "internet super slow on my phone and tv", "netflix keeps buffering"]
  es: ["el wifi está muy lento", "el internet anda lentísimo", "netflix se traba"]
intro: {en: "Slow Wi-Fi is so annoying. Let's figure out what's going on.", es: "..."}   # first line after they pick the problem
tip: {en: "Tip: restarting your internet box once a month keeps things running smoothly.", es: "..."}   # shown when resolved
requires: [scope, thing]   # context slots (buttons.SLOTS) asked one at a time before step 1
triage:             # checked once, after context is collected; first match wins
  - {when: {scope: one_device}, goto: "playbook:wifi_one_device"}
steps:
  - id: s1
    say: {en: "Quick check first: take your phone into the same room as your Wi-Fi box and try {thing} again. Is it better in there?", es: "..."}
    helper: near_box            # buttons: Much better there / Still slow there too / Where's the Wi-Fi box?
    how: {en: "The Wi-Fi box is usually where the internet cable comes into the house…", es: "..."}   # behind "Show me how"
    why: {en: "This tells us whether the internet itself is slow or the Wi-Fi just isn't reaching where you are.", es: "..."}
  - id: s2
    only_if: {near_box: same}   # step shown only on this path (slot or check value, or a list of values)
    label: {en: "restarted the internet box", es: "..."}   # optional; short past-tense line for Billy's summary ("Tried: …")
    say: {en: "Time to give your internet box a fresh start. Unplug its power cord, count to 30, and plug it back in.", es: "..."}
    how: {en: "It's the box where the internet cable comes in… If you have two boxes, plug the modem in first.", es: "..."}
    risk: low
  - id: s8
    say: {en: "One more thing, and it's totally optional: want to check your internet speed? I'll walk you through it.", es: "..."}
    helper: speed_check_guided   # Sure / Skip → fast.com walkthrough → type the one big number; result only feeds Billy's summary
  - id: s9
    say: {en: "...", es: "..."}
    risk: high                   # goes through the safety gate
    warning: {en: "This erases your Wi-Fi name and password. Text Billy before doing this.", es: "..."}
  - id: s10
    say: {en: "...", es: "..."}
    on: {no: provider}           # checked right after this step's answer: answer or verdict → target
links: [isp.outage, isp.support]   # resolved from providers.yaml (official pages only)
sources: [own, fcc:broadband-speed-guide]
```

Conditions are structured, never strings to evaluate. `triage.when` / `only_if` keys are a context slot (`buttons.SLOTS`) or a check verdict (`near_box`, `scope_verdict`, `congestion`, `lights_next`, `speed`); targets are a step id, `playbook:<id>`, `provider`, `escalate` or `resolved`. Escalation is the default when the steps run out. `signal_doctor/playbooks.py` validates all of this.

A step may also carry device-maker help links, shown as buttons and never fetched into the index: `links: [{label: {en, es}, url: "https://support.apple.com/102480"}]`. Only https URLs on apple.com, support.google.com or samsung.com are allowed; `.github/workflows/linkcheck.yml` checks them monthly with the provider links.

Rules for every playbook: 5–9 steps, each one action, ≤ 2 short sentences, no jargon (say "Wi-Fi box", "internet box", "the light that looks like a globe"). Easiest and safest steps first. Every step that involves finding a setting or a button gets a `how` (per device where it differs: `how: {iphone: {en, es}, android: {en, es}, other: {en, es}}`). Use slots `{device}`, `{carrier}`, `{isp}`, `{thing}` instead of generic wording. Give action steps an optional `label: {en, es}` (a few words, past tense, e.g. "restarted the internet box"); the summary's "Tried:" line uses it and falls back to the step id. `translate_playbooks.py` drafts `label.es` along with `say`, `why`, `how` and `warning`. Follow the voice rules in 01-pushback-and-spec. **Never make a speed test the first step**: diagnose with what they can see, and offer the guided speed check only near the end, as optional. Never a password, address or account number.

---

## Wi-Fi (6)

**W1 · Wi-Fi slow on everything** `wifi_slow_all`
- Check: slow on all devices? Wired device also slow? (if yes → I6)
- Context: slow on everything or one device (one → W3)? What's slow: videos / websites / video calls / everything (fills `{thing}`).
- Steps: "try {thing} next to the Wi-Fi box: better there?" (better → jump to placement / W4; can't find it → show how, then continue) → restart the box (with Show me how) → pause big downloads, backups, game updates → move the box up and out in the open → 5G network near the box → many devices? (→ I4) → evenings / apartment? (→ W6) → **optional guided speed check** (fast.com, one number; result only goes in the summary)
- Escalate: still slow after restart and the steps run out.

**W2 · No Wi-Fi at all** `wifi_none`
- Check: does the network name show up in the Wi-Fi list? Router lights on?
- Steps: check power and outlet → router lights (→ I2) → restart → look for the network name on another device → check the name/password sticker on the router (don't tell me the password) → try plugging a laptop in with a cable if possible
- Risky: factory reset (`risk: high`, gate).
- Escalate: no lights after outlet change; network missing after restart.

**W3 · One device can't connect** `wifi_one_device`
- Check: other devices fine? → yes means it's the device.
- Steps: airplane mode on/off → toggle Wi-Fi → restart the device → "Forget this network" then rejoin (have the password ready from the sticker, don't share it) → check date/time is automatic → turn off private address / VPN app temporarily → update the device → link to Apple/Google support page (link only)
- Escalate: still fails after forget + rejoin.

**W4 · Weak in certain rooms** `wifi_weak_rooms`
- Steps: where is the router (closet, floor, behind TV, kitchen)? → move it higher and central, out of cabinets → away from microwave, fish tanks, mirrors, thick walls → try the 5 GHz network near the router and 2.4 GHz far away (if two names exist) → if house is large or 2+ floors, a mesh system or extender helps (→ I5 if they have one) → Wi-Fi calling for phones in dead zones (→ C5)
- Escalate: wants a mesh recommendation (Billy's call).

**W5 · Connected but nothing loads** `wifi_connected_no_internet`
- Check: Wi-Fi icon shows connected but pages don't load; other devices too? (all → I1)
- Steps: open a website (not an app) to catch a "sign in" page (hotels, buildings) → turn Wi-Fi off/on → restart router → forget/rejoin → turn off VPN or ad-blocker apps → restart device
- Escalate: all devices show "no internet" → I1.

**W6 · Drops in and out / slow at busy times** `wifi_drops_congestion`
- Check: congestion questions (apartment? 10+ networks visible? worse evenings?)
- Steps: restart router → move router away from walls shared with neighbors → prefer 5 GHz near the router → open the router's app (if they have one) and look for "optimize" / "channel" / "auto" settings, without changing anything unfamiliar → check for many devices (→ I4) → note times it drops for Billy
- Risky: changing router settings manually (`risk: high`).
- Source: curated OpenWrt/Arch pages on channels (rewritten simply).

## Home internet / modem / router (6)

**I1 · Internet down for everything** `internet_down`
- Check: wired too? phone on cellular works? neighbors on the same company?
- Steps: check provider outage page (link) → modem lights (→ I2) → check cables are snug (coax/fiber/phone line, power) → restart modem then router → wait full 5 minutes → test with one device plugged into the modem directly if possible
- Provider: outage likely → link + call script ("Tell them: internet is down on all devices, lights are __, I restarted at __").
- Escalate: no outage, lights normal, still down.

**I2 · Lights off / blinking / red** `lights`
- Helper: lights picker (which light, color, solid/blinking).
- Generic meanings: no lights = no power; blinking during startup = normal for a few minutes; red or orange on the internet/globe light = no connection from the provider; all green/white solid = usually fine. Always say "usually" and link the maker's or provider's light guide.
- Steps: confirm power → wait 5 minutes after a restart → check cables → if red persists → I1 provider path.

**I3 · Safe restart** `restart`
- Used by many playbooks. Steps: unplug modem and router (or the combo box) → wait 30 seconds → plug modem in, wait until lights settle (2–5 min) → plug router in → wait 2 minutes → test.
- Never press the pinhole reset button (that's a factory reset, gated).

**I4 · Too many devices / heavy use** `too_many_devices`
- Steps: count what's connected (phones, TVs, cameras, game consoles) → pause big uploads (cloud photo backup, security cameras), game downloads, 4K streams → "is it better now?" → schedule updates overnight → if constantly maxed out, plan may be too small (→ I6 / provider)
- Escalate: wants a plan recommendation.

**I5 · Mesh or extender not working** `mesh_extender`
- Steps: is the main router working (test near it)? → restart the satellite/extender → move it halfway between router and dead zone (not in the dead zone) → check its light color in its app → restart the whole system main-first → re-pair via the maker's app (link to maker support only)
- Risky: resetting the satellite (`risk: high`).

**I6 · Slower than what I pay for** `slower_than_plan`
- This is the one playbook where a speed number is the point, so the guided check comes early, but only after "Is it slow next to the Wi-Fi box too?" and with the full walkthrough. Plan speed is optional ("about how fast is your plan, if you know?").
- Steps: near-box check → restart → guided speed check next to the box → if they have a computer with a cable, check that too (Show me how) → try again at a different time → compare (Wi-Fi often gets 50–70% of plan; wired should be close) → if far below plan more than once → provider with the number
- Provider path with numbers in the summary.

## Cell (6)

**C1 · No bars / No Service / SOS only** `cell_no_service`
- Check: everywhere or one place? Others with the same carrier nearby OK?
- Steps: airplane mode on 15 s, off → restart phone → check carrier outage page + coverage map (links) → check for carrier settings / software update → remove and reinsert SIM if physical (only the tray, with the tool) → if eSIM, don't delete it (gated warning) → if only at home: Wi-Fi calling (→ C5)
- Risky: deleting/resetting eSIM or "Reset network settings" (`risk: high`; reset network settings erases saved Wi-Fi passwords).
- Provider: account/suspension/billing → contact carrier.

**C2 · Dropped calls** `cell_dropped_calls`
- Steps: where do drops happen (home, car, one spot)? → check coverage map → turn on Wi-Fi calling at home → update phone → restart → remove thick/metal case as a test → check if one network mode toggle exists (link to Apple/Google page only)
- Escalate: drops everywhere on a new phone → carrier/device warranty.

**C3 · Texts not sending** `cell_texts`
- Check: to everyone or one person? iPhone to Android? Group texts?
- Steps: check signal / Wi-Fi → restart → iPhone: check iMessage and "Send as SMS" setting (link Apple page) → Android: check messaging app is default and chat features status (link Google page) → check the number isn't blocked → try sending to Billy as a test
- Provider: still fails → carrier (could be account).

**C4 · Slow mobile data** `cell_slow_data`
- Steps: check bars → airplane mode toggle → check if Low Data / Data Saver is on (Show me how) → check plan data limit (contact carrier for plan details, don't ask for account) → restart → try another spot
- Provider: data limit reached / throttling → carrier.

**C5 · Wi-Fi calling** `cell_wifi_calling`
- Steps: is Wi-Fi working? → turn on Wi-Fi Calling (link to Apple or Google steps, and carrier page) → it may ask for an emergency address: that goes to the carrier, never to this app → restart → check it shows "Wi-Fi" next to the carrier name
- Note: never ask the user for their address in chat.

**C6 · Bad signal at home only** `cell_home_signal`
- Steps: coverage map for the address (user enters it on the carrier's site, not here) → Wi-Fi calling (C5) → move near windows → check building materials (metal roof, basement) → ask carrier about signal boosters / network extenders
- Escalate: wants a booster recommendation.

## Cross-cutting (1)

**X1 · Bill, plan, account, contract** `billing_account`
- One step: "That's something only your provider can see. Here's their support page." + what to have ready (don't share it here).
- Triggered by router words like bill, charge, plan, upgrade, contract, cancel, factura, cobro, plan, contrato.

---

### Shared snippets (in `data/playbooks/_shared.yaml`)
- Restart steps (I3) with Show me how, guided speed check walkthrough (fast.com, one number), rotating acknowledgments (EN/ES), "where's my router?" photo-free description, "I can't do this step" responses, safety warnings text (EN/ES), provider call script template.
