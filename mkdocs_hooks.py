"""MkDocs hook: README.md gives each solve as a code block, then other
versions of the same solve, each folded in <details><summary>Label</summary>,
so GitHub shows them on a click. On the docs site the versions become tabs
of the solve. The first block, the unfolded one, is the first tab: mu +
pydsa when a fold is named mu, and mu when no fold is.

The reference gives each example as a REPL session, a ```mu-session block.
On the site the session is a tab, and a second tab has the Python that mu
compiles its inputs to, so that Python is never written by hand. Each entry
of the reference, a heading with data-spec="anchor", links to that section
of the latest spec, as an entry of an API reference links to its source.

The version history is built from the specs: each spec starts with what
changed since the version before, and versions.md gets that section of
every spec, newest first.

The playground compiles mu in the browser, in Pyodide, with mulang and
pydsa zipped into the site. The stylesheet and the playground's files are
asked for with a hash of their sources, ?v=..., so a deploy is seen at
once and not after a browser's cached copy runs out."""

import hashlib
import re
import zipfile
from functools import partial
from pathlib import Path

from markdown import Extension
from markdown.preprocessors import Preprocessor
from mkdocs.utils import get_relative_url

import mulang
from mulang import MuError, compile_stmts
from mulang.repl import session

FENCE = r"```\w*\n(?:(?!```).*\n)*```"
FOLD = rf"\n\n<details><summary>(.+)</summary>\n\n({FENCE})\n\n</details>"
SOLVE = re.compile(rf"^({FENCE})((?:{FOLD})+)$", re.M)


def indent(block):
    return "\n".join("    " + line if line else line for line in block.split("\n"))


def tabs(first, m):
    folds = re.findall(FOLD, m.group(2))
    # a solve with no mu fold has no library version: its first block is mu
    if all(name != "mu" for name, _ in folds):
        first = "mu"
    parts = [f'===! "{first}"\n\n{indent(m.group(1))}']
    parts += [f'=== "{name}"\n\n{indent(block)}' for name, block in folds]
    return "\n\n".join(parts)


SESSION = re.compile(r"^```mu-session\n((?:(?!```).*\n)*)```$", re.M)


def python_of(text):
    """The Python mu compiles a session's inputs to. An input the session
    shows failing is left out."""
    imports, helpers, chunks = {}, {}, []
    for src, _ in session(text):
        try:
            imps, hs, code = compile_stmts(src, last="{}")
        except MuError:
            continue
        imports |= dict.fromkeys(imps)
        helpers |= dict.fromkeys(hs)
        chunk = code.rstrip("\n")
        # a def is set apart from the lines around it
        if chunks and ("\n" in chunk or "\n" in chunks[-1]):
            chunks.append("")
        chunks.append(chunk)
    head = list(imports)
    if helpers:
        head.append("# and the helpers mu pastes in: " + ", ".join(helpers))
    return "\n".join(head + [""] * bool(head) + chunks)


def session_tabs(m):
    mu = f"```mu-session\n{m.group(1)}```"
    py = f"```python\n{python_of(m.group(1))}\n```"
    return f'===! "mu"\n\n{indent(mu)}\n\n=== "Python"\n\n{indent(py)}'


class Sessions(Preprocessor):
    def run(self, lines):
        return SESSION.sub(session_tabs, "\n".join(lines)).split("\n")


class Toggles(Preprocessor):
    def __init__(self, md, first):
        super().__init__(md)
        self.first = first

    def run(self, lines):
        return SOLVE.sub(partial(tabs, self.first), "\n".join(lines)).split("\n")


class TogglesExtension(Extension):
    def __init__(self, first):
        super().__init__()
        self.first = first

    def extendMarkdown(self, md):
        # after snippets (32) pastes README.md in, and before superfences
        # and the raw HTML stash read the text
        md.preprocessors.register(Toggles(md, self.first), "toggles", 31.5)
        md.preprocessors.register(Sessions(md), "sessions", 31.4)


STAMPED = re.compile(r'((?:stylesheets/extra\.css|javascripts/playground\.js))"')
STAMP = [""]


def sources():
    """The files the stamp is a hash of: the stylesheet, the playground's
    page script and Python, and the packages zipped for it."""
    import pydsa

    docs = Path(__file__).parent / "docs"
    yield docs / "stylesheets" / "extra.css"
    yield from sorted((docs / "javascripts").glob("playground.*"))
    for module in (mulang, pydsa):
        package = Path(module.__file__).parent
        files = [*package.rglob("*.py"), *package.rglob("*.mu")]
        yield from sorted(f for f in files if "__pycache__" not in f.parts)


def on_config(config):
    config.markdown_extensions.append(TogglesExtension("mu + pydsa"))
    h = hashlib.sha256()
    for f in sources():
        h.update(f.name.encode() + b"\0" + f.read_bytes())
    STAMP[0] = h.hexdigest()[:10]
    return config


def on_post_page(output, **kwargs):
    # playground.js asks for playground.py and packages.zip with its own ?v=
    return STAMPED.sub(rf'\1?v={STAMP[0]}"', output)


DARK_SOURCE = re.compile(r'\s*<source media="\(prefers-color-scheme: dark\)"[^>]*>')


ENTRY = re.compile(r'(<h3 [^>]*data-spec="([^"]+)"[^>]*>.*?)(<a class="headerlink")')


def latest_spec(files):
    """The file of the latest spec, spec/v0.23.md say."""
    specs = [f for f in files if re.fullmatch(r"spec/v\d+\.\d+\.md", f.src_uri)]
    return max(specs, key=lambda f: tuple(map(int, re.findall(r"\d+", f.src_uri))))


def spec_links(html, page, files):
    spec = get_relative_url(latest_spec(files).url, page.url)

    def link(m):
        a = f'<a class="mu-spec" href="{spec}#{m.group(2)}" title="This form in the spec">[spec]</a>'
        return m.group(1) + a + m.group(3)

    return ENTRY.sub(link, html)


def on_page_content(html, page, files, **kwargs):
    # README.md gives each glyph a white file for the dark theme of GitHub.
    # The docs site has its own theme switch, and extra.css inverts the
    # black file there, so the white file is removed.
    return spec_links(DARK_SOURCE.sub("", html), page, files)


CHANGES = re.compile(r"^## Changes since [\d.]+\n(.*?)(?=^## |\Z)", re.M | re.S)


def version_of(path):
    return tuple(map(int, re.findall(r"\d+", Path(path).stem)))


def history():
    """The markdown of the version history: for each spec, newest first, its
    version, a link to it, and what changed since the version before. A
    link inside the spec, `(#loops)` or `(v0.1.md)`, points into spec/."""
    out = []
    specs = (Path(__file__).parent / "spec").glob("v*.md")
    for path in sorted(specs, key=version_of, reverse=True):
        version = ".".join(map(str, version_of(path)))
        m = CHANGES.search(path.read_text())
        changes = m.group(1).strip() if m else "The first version."
        changes = re.sub(r"\]\(#", f"](spec/{path.name}#", changes)
        changes = re.sub(r"\]\((v[\d.]+\.md)", r"](spec/\1", changes)
        out.append(f"## {version}\n\n[{version} spec](spec/{path.name})\n\n{changes}")
    return "\n\n".join(out)


def on_page_markdown(markdown, page, **kwargs):
    if page.file.src_uri == "versions.md":
        return markdown.replace("<!-- versions -->", history())
    return markdown


def on_post_build(config, **kwargs):
    """The playground compiles in the browser, with this mulang and with
    pydsa as its library: their .py and .mu files, zipped next to
    playground.js, for Pyodide to unpack. With them, the Python of each of
    pydsa's mu modules, where pydsa keeps it, named for a hash of the .mu
    and of this mulang: the browser imports them without transpiling."""
    import pydsa
    from pydsa._mu import built

    out = Path(config.site_dir) / "javascripts" / "packages.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for module in (mulang, pydsa):
            package = Path(module.__file__).parent
            for f in sorted([*package.rglob("*.py"), *package.rglob("*.mu")]):
                if "__pycache__" not in f.parts:  # subpackages too: mulang/parser/
                    z.write(f, f"{package.name}/{f.relative_to(package)}")
        for mu in sorted(Path(pydsa.__file__).parent.glob("*.mu")):
            py = built(mu)
            z.write(py, f"pydsa/__pycache__/{py.name}")
