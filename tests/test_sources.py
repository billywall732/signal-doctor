"""fetch_sources.py and ingest.py without network or the real embedding model."""

import sys
from pathlib import Path

import pytest
from llama_index.core.embeddings import MockEmbedding

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch_sources as fs  # noqa: E402

from signal_doctor.rag import ingest  # noqa: E402

WIKI = """<html><body><div class="sidebar"><h2>Learn about OpenWrt</h2></div>
<div class="dw-content-page"><h1>Wi-Fi config</h1><p>Intro &amp; setup.</p>
<h2>Options</h2><pre>option channel 6</pre><p>Config table.</p>
<h2>htmode: Wi-Fi channel width</h2><p>Wider channels mean more interference.</p>
<h3>40 MHz</h3><ul><li>Avoid on 2.4 GHz</li></ul><table><tr><th>Use</th><td>20 MHz</td></tr></table>
<h2>Next topic</h2><p>Not kept.</p></div><footer>CC Attribution-Share Alike 4.0 International</footer></body></html>"""


def test_extract_keeps_only_the_listed_sections_and_drops_code():
    text = fs.extract(WIKI, "openwrt", ["htmode: Wi-Fi channel width"])
    assert text.startswith("## htmode: Wi-Fi channel width")
    assert "### 40 MHz" in text and "- Avoid on 2.4 GHz" in text and "Use | 20 MHz" in text
    for gone in ("Learn about OpenWrt", "option channel 6", "Not kept", "Intro", "Attribution"):
        assert gone not in text


def test_extract_reads_only_main_on_fcc_pages():
    html = "<nav><p>Menu</p></nav><main><h1>Speed</h1><p>Email: 1 Mbps</p><script>x()</script></main><footer>Foot</footer>"
    assert fs.extract(html, "fcc") == "# Speed\n\nEmail: 1 Mbps\n"


def test_every_playbook_source_id_is_on_the_allowlist():
    used = {s for p in Path("data/playbooks").glob("*.yaml")
            for s in __import__("yaml").safe_load(p.read_text(encoding="utf-8")).get("sources", []) if s != "own"}
    assert used <= {i for e in fs.ALLOWLIST for i in e["ids"]}


def test_a_page_without_its_license_notice_is_never_saved(monkeypatch, tmp_path):
    monkeypatch.setattr(fs, "RAW", tmp_path / "raw")
    monkeypatch.setattr(fs, "download", lambda url: WIKI.replace("Attribution-Share Alike", "Some other"))
    entry = next(e for e in fs.ALLOWLIST if e["name"] == "openwrt-wifi-channels")
    with pytest.raises(ValueError, match="license notice not found"):
        fs.build(entry)
    assert not (tmp_path / "raw").exists()


def test_nothing_is_written_when_any_page_fails(monkeypatch, tmp_path):
    for name in ("RAW", "TEXT"):
        monkeypatch.setattr(fs, name, tmp_path / name.lower())
    monkeypatch.setattr(fs, "LICENSE_MD", tmp_path / "LICENSE.md")
    monkeypatch.setattr(fs, "download", lambda url: WIKI)  # FCC files are missing, so those fail
    assert fs.main() == 1
    assert not (tmp_path / "text").exists() and not (tmp_path / "LICENSE.md").exists()


def test_ingest_builds_once_with_metadata(tmp_path):
    text_dir = tmp_path / "text"
    text_dir.mkdir()
    entry = fs.ALLOWLIST[0]
    (text_dir / "a.txt").write_text(fs.header(entry, "2026-12-01") + "Email needs 1 Mbps. " * 200, encoding="utf-8")
    embed = MockEmbedding(embed_dim=8)
    index = ingest.build_index(db_dir=tmp_path / "db", text_dir=text_dir, embed=embed)
    count = index.vector_store._collection.count()
    assert count > 1  # chunked
    node = index.as_retriever(similarity_top_k=1).retrieve("speed")[0].node
    assert node.metadata["url"] == entry["url"] and node.metadata["license"].startswith("Public domain")
    again = ingest.build_index(db_dir=tmp_path / "db", text_dir=text_dir, embed=embed)
    assert again.vector_store._collection.count() == count  # loaded, not rebuilt
