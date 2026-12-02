"""Signal Doctor: Gradio 6 Blocks UI over the LangGraph flow (signal_doctor/graph).

python app.py            runs locally (127.0.0.1)
python app.py --lan      reachable from a phone on the same Wi-Fi
python app.py --public   for the Cloudflare Tunnel: 127.0.0.1 only, SD_PASSWORD required (start-public.bat)
Nothing is stored: each browser tab has one Session in server memory, dropped after 30 idle minutes.
"""

import os
import sys

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")  # before importing gradio

from dotenv import load_dotenv  # noqa: E402

# Before the signal_doctor imports: they read SD_DAILY_LLM_CALLS etc. at import time. Values are never printed.
# Not under pytest: tests must never see the real API key.
if "pytest" not in sys.modules:
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

import html  # noqa: E402
import re  # noqa: E402

import gradio as gr  # noqa: E402

from pathlib import Path  # noqa: E402

from signal_doctor import buttons  # noqa: E402
from signal_doctor.graph.build import Session, build_graph  # noqa: E402
from signal_doctor.graph.nodes import PROVIDERS  # noqa: E402
from signal_doctor.i18n import t  # noqa: E402
from signal_doctor.tools.pii import scrub_pii  # noqa: E402

IDLE_SECONDS = 30 * 60
ASSETS = Path(__file__).resolve().parent / "assets"
LOGO = ASSETS / "signal-doctor-logo.svg"
ICON_192, ICON_512 = ASSETS / "signal-doctor-192.png", ASSETS / "signal-doctor-512.png"


def logo_svg() -> str:
    """The logo inlined in the header, without its metadata block (C2PA provenance, ~8 KB)."""
    svg = re.sub(r"<metadata>.*?</metadata>", "", LOGO.read_text(encoding="utf-8"), flags=re.DOTALL)
    return svg.replace("<svg ", '<svg class="logo" aria-hidden="true" focusable="false" ', 1)


def file_url(path: Path) -> str:
    return f"/gradio_api/file={path.as_posix()}"


# Gradio builds the PWA manifest icons (192 and 512 PNG) from favicon_path, so that is the 512 PNG;
# the SVG is the browser-tab icon and the 192 PNG the iPhone home-screen icon (iOS ignores the manifest).
HEAD = (f'<link rel="icon" type="image/svg+xml" href="{file_url(LOGO)}">'
        f'<link rel="apple-touch-icon" sizes="192x192" href="{file_url(ICON_192)}">')


def label(btn: str, lang: str, in_step: bool) -> str:
    """Button text: provider names come from providers.yaml; step answers read differently from yes/no."""
    if btn in buttons.PROVIDER_BUTTONS:
        return PROVIDERS[btn]["name"]
    if in_step and btn in ("yes", "no"):
        return t("btn_step_" + btn, lang)
    return t("btn_" + btn, lang)


def to_chat(view: dict) -> tuple[list[dict], list[str]]:
    """Graph messages -> Chatbot messages, plus the summary texts (user's language, English) if any."""
    chat, summary = [], []
    for m in view["messages"]:
        if m["type"] == "text":
            chat.append({"role": "assistant", "content": m["text"]})
        elif m["type"] == "links":
            chat.append({"role": "assistant", "content": "\n".join(f"- [{x['label']}]({x['url']})" for x in m["links"])})
        elif m["type"] == "summary":
            summary = [m["user_lang_text"], m["english_text"]]
    return chat, summary


def step_html(view: dict, lang: str) -> str:
    """Small progress bar plus the step's Why? (canned text, so it's free)."""
    step = view.get("step")
    if not step:
        return ""
    done, total = step["progress"]
    bar = "".join(f'<i class="{"on" if i < done else ""}"></i>' for i in range(total))
    why = f"<details><summary>{t('why', lang)}</summary>{html.escape(step['why'])}</details>" if step.get("why") else ""
    return f'<div class="prog" role="progressbar" aria-valuenow="{done}" aria-valuemax="{total}">{bar}</div>{why}'


def make_demo(graph) -> gr.Blocks:
    def show(session: Session, view: dict, chat: list):
        lang = view.get("lang") or session.lang
        new, summary = to_chat(view)
        mine, english = (summary + ["", ""])[:2]
        return (
            session, view, chat + new, step_html(view, lang),
            gr.update(value=mine, visible=bool(summary), label=t("summary_yours", lang)),
            gr.update(value=english, visible=bool(summary) and lang != "en", label=t("summary_english", lang)),
            gr.update(placeholder=t("type_here", lang), value=""),
        )

    def start(lang: str, session: Session | None = None):
        if session:
            session.close()
        session = Session(graph, "es" if lang == "es" else "en")
        return show(session, session.start(), [])

    def tap(btn: str, session: Session | None, chat: list):
        if session is None:  # idle session expired: begin again
            return start("en")
        view = session.send(f"btn:{btn}")
        tapped = label(btn, session.lang, bool(view.get("step")))
        return show(session, view, chat + [{"role": "user", "content": tapped}])

    def typed(text: str, session: Session | None, chat: list):
        text = text.strip()
        if session is None:
            return start("en")
        if not text:
            return (gr.skip(),) * 7
        view = session.send(text)
        shown, _ = scrub_pii(text)  # never echo a password, address or account number back on screen
        return show(session, view, chat + [{"role": "user", "content": shown}])

    def start_over(session: Session | None):
        lang = session.lang if session else "en"
        return start(lang, session)

    with gr.Blocks(title="Signal Doctor", fill_height=True, elem_classes="app") as demo:
        session = gr.State(None, time_to_live=IDLE_SECONDS, delete_callback=lambda s: s and s.close())
        view = gr.State({})
        with gr.Row(elem_classes="top"):
            gr.HTML(f'<div class="brand">{logo_svg()}<span><b>Signal Doctor</b><small>Off the Wall</small></span></div>')
            lang = gr.Radio([("EN", "en"), ("ES", "es")], value="en", show_label=False, elem_classes="seg", container=False)
            big = gr.Checkbox(label="A+", value=False, elem_classes="iconbtn", container=False)
            again = gr.Button("↺", elem_classes="iconbtn", scale=0, min_width=44)
        chat = gr.Chatbot(show_label=False, elem_classes="log", height="60vh", sanitize_html=True, buttons=[])
        step = gr.HTML()
        mine = gr.Textbox(visible=False, lines=6, buttons=["copy"], interactive=False, render=False)
        english = gr.Textbox(visible=False, lines=6, buttons=["copy"], interactive=False, render=False)
        box = gr.Textbox(show_label=False, max_length=500, submit_btn=True, container=False, render=False)
        outputs = [session, view, chat, step, mine, english, box]

        @gr.render(inputs=[view])
        def chips(v):
            ids = v.get("buttons") or []
            in_step = bool(v.get("step"))
            with gr.Row(elem_classes="controls"):
                for i, btn in enumerate(ids):
                    b = gr.Button(label(btn, v.get("lang") or "en", in_step), size="md", min_width=44, scale=0,
                                  elem_classes="chip primary" if i == 0 and in_step else "chip")
                    b.click(lambda s, c, btn=btn: tap(btn, s, c), [session, chat], outputs)

        mine.render()
        english.render()
        box.render()
        box.submit(typed, [box, session, chat], outputs)
        again.click(start_over, [session], outputs)
        lang.change(start, [lang, session], outputs)
        big.change(None, [big], None, js="(on) => document.body.classList.toggle('big-text', on)")
        # Default language from the browser; the first typed Spanish message also switches (graph side).
        demo.load(start, [lang], outputs, js="() => [navigator.language.toLowerCase().startsWith('es') ? 'es' : 'en']")
    return demo


CSS = """
:root{--bg:#f3efe6;--surface:#fffdf8;--ink:#161513;--rule:#ddd7c9;--accent:#8fbf2e;--brand:#ff5a1f;--link:#b33d0c}
@media (prefers-color-scheme:dark){:root{--bg:#121110;--surface:#1c1b19;--ink:#f1ede4;--rule:#33302b;--accent:#9ccc3c;
  --brand:#ff6a33;--link:#ff8a5c}}
.gradio-container{max-width:480px!important;margin:0 auto!important;padding:0 8px!important}
.app .top{align-items:center;gap:8px;flex-wrap:wrap!important;border-top:2px solid var(--accent)}
.app .top>:first-child{flex:1 0 auto!important;min-width:fit-content!important}  /* title never squeezed under EN/ES */
.brand{display:flex;align-items:center;gap:10px}.brand .logo{width:36px;height:36px;flex:none}
.brand b{display:block;white-space:nowrap;font-weight:780;font-size:1.12em}.brand small{color:#77736a;font-size:.72em}
.chip{min-height:44px!important;border-radius:999px!important;border:1.5px solid var(--ink)!important;font-weight:600!important}
.chip.primary{background:var(--brand)!important;border-color:var(--brand)!important;color:#141311!important}
.iconbtn{min-height:44px;min-width:44px}
.controls{flex-wrap:wrap!important;gap:8px!important}
.controls .chip{flex:1 1 calc(50% - 4px)!important;min-width:0!important;white-space:normal!important;overflow-wrap:anywhere}
.prog{display:flex;gap:4px;margin:6px 0}.prog i{flex:0 0 18px;height:4px;border-radius:2px;background:var(--rule)}
.prog i.on{background:var(--accent)}
details summary{cursor:pointer;color:var(--link);font-weight:600}
body.big-text .gradio-container{font-size:1.18rem}
body.big-text .chip{font-size:1.1rem!important}
"""


def launch_options(argv: list[str], env: dict) -> dict:
    """Where to listen and whether to require the password.

    (default)  127.0.0.1, password only if SD_PASSWORD is set (local testing)
    --lan      0.0.0.0, so a phone on the same Wi-Fi can open it
    --public   127.0.0.1 only, for the Cloudflare Tunnel on this PC: the password is required
    """
    public, lan = "--public" in argv, "--lan" in argv
    if public and lan:
        raise SystemExit("--public and --lan can't be used together: the tunnel needs 127.0.0.1 only")
    password = env.get("SD_PASSWORD", "").strip()
    if (public or env.get("SPACE_ID")) and not password:
        raise SystemExit("SD_PASSWORD is not set: refusing to start a public Signal Doctor without the password")
    return {"server_name": "0.0.0.0" if lan else "127.0.0.1", "server_port": 7860,
            "auth": [("family", password)] if password else None, "lan": lan}


def main() -> None:
    options = launch_options(sys.argv[1:], dict(os.environ))  # before loading models: fail fast

    from signal_doctor.llm import Answerer
    from signal_doctor.rag.retriever import retrieve
    from signal_doctor.rag.router import Router

    retrieve("warm up", k=1)  # builds chroma_db/ at startup if it's missing
    demo = make_demo(build_graph(router=Router(), llm=Answerer()))
    if options.pop("lan"):
        import socket

        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 80))  # no packet sent; finds this PC's LAN address
            print(f"On your phone (same Wi-Fi), open: http://{probe.getsockname()[0]}:7860")
    demo.launch(**options, pwa=True, css=CSS, theme=gr.themes.Base(), footer_links=[], favicon_path=ICON_512,
                head=HEAD, allowed_paths=[str(ASSETS)])


if __name__ == "__main__":
    main()
