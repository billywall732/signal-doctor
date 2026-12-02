"""UI helpers in app.py (no browser, no model): labels, message rendering, step info."""

import pytest

import app
from signal_doctor import buttons
from tests.test_graph import no_llm
from signal_doctor.graph.build import Session, build_graph


@pytest.mark.parametrize("lang", ["en", "es"])
def test_every_button_has_a_label(lang):
    for btn in buttons.ALL | buttons.PROVIDER_BUTTONS | {buttons.SOMETHING_ELSE}:
        assert app.label(btn, lang, in_step=False)
    assert app.label("yes", "es", in_step=True) == "¡Ya se arregló!"
    assert app.label("spectrum", "es", in_step=False) == "Spectrum"


def test_messages_links_and_summary_render():
    view = {"messages": [{"type": "text", "text": "Hi"},
                         {"type": "links", "links": [{"label": "FCC", "url": "https://www.fcc.gov/"}]},
                         {"type": "summary", "user_lang_text": "Resumen", "english_text": "Summary"}]}
    chat, summary = app.to_chat(view)
    assert chat == [{"role": "assistant", "content": "Hi"}, {"role": "assistant", "content": "- [FCC](https://www.fcc.gov/)"}]
    assert summary == ["Resumen", "Summary"]


def test_step_html_shows_progress_and_escaped_why():
    html = app.step_html({"step": {"progress": [2, 4], "why": "<b>x</b>"}}, "es")
    assert html.count('class="on"') == 2 and html.count("<i ") == 4
    assert "¿Por qué?" in html and "&lt;b&gt;" in html
    assert app.step_html({"step": None}, "en") == ""


def test_demo_builds_and_a_real_step_renders():
    assert app.make_demo(build_graph(llm=no_llm)) is not None
    session = Session(build_graph(llm=no_llm))
    session.start()
    for turn in ["btn:wifi", "btn:wifi_one_device", "btn:iphone"]:
        view = session.send(turn)
    labels = [app.label(b, "en", bool(view["step"])) for b in view["buttons"]]
    assert labels[0] == "That fixed it!" and app.step_html(view, "en").startswith('<div class="prog"')


def test_logo_and_icons():
    svg = app.logo_svg()
    assert svg.startswith('<svg class="logo"') and "c2pa" not in svg.split(">", 1)[1] and "<metadata>" not in svg
    assert app.ICON_192.exists() and app.ICON_512.exists()
    assert app.file_url(app.LOGO) in app.HEAD and app.file_url(app.ICON_192) in app.HEAD


def test_public_listens_on_localhost_only_and_requires_the_password():
    opts = app.launch_options(["--public"], {"SD_PASSWORD": "pw"})
    assert opts["server_name"] == "127.0.0.1" and opts["auth"] == [("family", "pw")] and not opts["lan"]
    for env in ({}, {"SD_PASSWORD": "  "}):
        with pytest.raises(SystemExit, match="SD_PASSWORD"):
            app.launch_options(["--public"], env)
    with pytest.raises(SystemExit, match="together"):
        app.launch_options(["--public", "--lan"], {"SD_PASSWORD": "pw"})


def test_local_and_lan_modes():
    assert app.launch_options([], {})["server_name"] == "127.0.0.1" and app.launch_options([], {})["auth"] is None
    assert app.launch_options(["--lan"], {})["server_name"] == "0.0.0.0"
