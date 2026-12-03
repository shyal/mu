"""The sessions of the reference run: each input goes through a fresh REPL,
and what the REPL prints is what the page shows, as the examples in the
docstrings of more-itertools are doctests. Each entry's `[spec]` anchor is
a section of the latest spec."""

import re
from pathlib import Path

import pytest

from mulang.repl import Repl, session

ROOT = Path(__file__).resolve().parent.parent
REFERENCE = ROOT / "docs" / "reference.md"
TEXT = REFERENCE.read_text()
SESSIONS = re.findall(r"^```mu-session\n((?:(?!```).*\n)*)```$", TEXT, re.M)
# the heading above each session, so a failure names its entry
ENTRIES = [
    re.findall(r"^### (.*?) \{", TEXT[: TEXT.index(s)], re.M)[-1] for s in SESSIONS
]


@pytest.mark.parametrize("text", SESSIONS, ids=ENTRIES)
def test_session(text):
    repl = Repl()
    for src, printed in session(text):
        assert repl.run(src) == printed, src


def slug(heading):
    """The anchor MkDocs gives a heading."""
    text = re.sub(r"[^\w\s-]", "", heading).strip().lower()
    return re.sub(r"[-\s]+", "-", text)


def test_spec_anchors():
    latest = max(
        (ROOT / "spec").glob("v*.md"),
        key=lambda p: tuple(map(int, re.findall(r"\d+", p.stem))),
    )
    anchors = {slug(h) for h in re.findall(r"^#+ (.*)$", latest.read_text(), re.M)}
    wanted = set(re.findall(r'data-spec="([^"]+)"', TEXT))
    assert wanted - anchors == set()
