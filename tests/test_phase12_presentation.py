"""Offline presentation artifact structure checks."""
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Slides(HTMLParser):
    def __init__(self):
        super().__init__()
        self.count = 0
        self.external = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "section" and a.get("class") == "slide":
            self.count += 1
        for key in ("src", "href"):
            if a.get(key, "").startswith(("http://", "https://")):
                self.external.append(a[key])


def test_presentation_is_self_contained_and_has_ten_slides():
    html = (ROOT / "docs/presentation/index.html").read_text(encoding="utf-8")
    parser = Slides()
    parser.feed(html)
    assert parser.count == 10
    assert parser.external == []
    assert "lang=\"az\"" in html
    assert "Real AI dəqiqliyi" in html


def test_notes_disclose_live_limits_and_evidence():
    notes = (ROOT / "docs/presentation/README.md").read_text(encoding="utf-8")
    assert "fixture replay does not prove model performance" in notes
    assert "47510123089" in notes and "47511422123" in notes
    assert "formal sign-off" in notes
