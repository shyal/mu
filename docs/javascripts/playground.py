"""The playground's side in Pyodide: mu in, both panes' lines out, and a
run's output. playground.js runs this file once mulang is unpacked, then
calls render on every change and run on Run."""

import ast
import importlib
import inspect
import io
import linecache
import re
import sys
import time
import traceback
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import mulang
from mulang import BUILTINS
from mulang.__main__ import compiled

from pygments import lex
from pygments.formatters import HtmlFormatter
from pygments.lexers.python import PythonLexer

from mulang import MuError, transpile
from mulang.pygments_lexer import MuLexer

def public_defs(module):
    """The public defs and classes a module defines itself."""
    tree = ast.parse(inspect.getsource(module))
    return [n.name for n in tree.body
            if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and not n.name.startswith("_")]


def use_pydsa():
    """pydsa as the library, as a project's profile has it: a solve that
    calls one of its helpers gets it pasted. A module is registered whole,
    which reads it once; in one with a name that mulang.library cannot
    follow, one imported from a sibling module under another name, each
    name is registered alone and that one left out."""
    import pydsa

    for path in sorted(Path(pydsa.__file__).parent.glob("[!_]*.mu")):
        module = importlib.import_module(f"pydsa.{path.stem}")
        try:
            mulang.library(module)
            continue
        except Exception:
            pass
        for name in public_defs(module):
            try:
                mulang.library(module, name)
            except Exception:
                pass


use_pydsa()

# no stripping and no newline added: the left pane's highlighted copy must
# be the textarea's text, character for character
MU = MuLexer(stripnl=False, ensurenl=False)
PY = PythonLexer()
HTML = HtmlFormatter(nowrap=True)


def lines_of(text, lexer):
    """The highlighted HTML of each line of text, without its newline. A
    token over several lines, a docstring say, is closed and opened again
    at each newline, so each line stands alone."""
    out = [html.rstrip("\n") for _, html in HTML._format_lines(lex(text, lexer))]
    n = text.count("\n") + 1
    return out[:n] + [""] * (n - len(out))


def folded(code, origin):
    """The Python and its origins with the helpers mu pastes in left out,
    named in one comment under the imports, as the reference's Python tabs
    give them. A helper is a top-level def, class or assignment of no mu
    line. What comes before the file's own code, its docstring, imports and
    such, is set a blank line apart, the imports and the comment none; the
    file's own code is as mu wrote it."""
    tree = ast.parse(code)
    lines = code.split("\n")
    origin = list(origin) + [None] * (len(lines) - len(origin))  # the last newline's

    def span(s):
        first = min([s.lineno] + [d.lineno for d in getattr(s, "decorator_list", [])])
        return range(first - 1, s.end_lineno)

    def helper(s):
        return origin[s.lineno - 1] is None and isinstance(
            s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Assign, ast.AnnAssign))

    names = []
    for s in filter(helper, tree.body):
        names += [s.name] if hasattr(s, "name") else [
            n.id for t in (s.targets if isinstance(s, ast.Assign) else [s.target])
            for n in ast.walk(t) if isinstance(n, ast.Name)]
    if not names:
        return code, origin
    own = next((k for k, s in enumerate(tree.body) if origin[s.lineno - 1] is not None), len(tree.body))

    # before the own code: (is an import, its lines) for each statement kept
    head = [(isinstance(s, (ast.Import, ast.ImportFrom)), [(lines[k], None) for k in span(s)])
            for s in tree.body[:own] if not helper(s)]
    at = max([k + 1 for k, (imp, _) in enumerate(head) if imp], default=0)
    # the public ones: a private one is there for one of those
    public = [n for n in dict.fromkeys(names) if not n.startswith("_")] or names
    note = "# and the helpers mu pastes in: " + ", ".join(public)
    head.insert(at, (True, [(note, None)]))  # set no blank line from the imports
    out = []
    for k, (imp, block) in enumerate(head):
        if k and not (imp and head[k - 1][0]):
            out.append(("", None))
        out += block

    if own < len(tree.body):
        dropped = {k for s in filter(helper, tree.body[own:]) for k in span(s)}
        start = span(tree.body[own])[0]
        body = [(lines[k], origin[k]) for k in range(start, len(lines)) if k not in dropped]
        while body and not body[-1][0]:
            body.pop()
        out += [("", None)] * 2 * bool(out) + body
    return "\n".join(line for line, _ in out) + "\n", [o for _, o in out] + [None]


def single(code, origin):
    """The Python and its origins with each run of blank lines made one, as
    the reference's Python tabs set things apart. Copy still has the file
    as mu wrote it."""
    lines = code.rstrip("\n").split("\n")
    origin = list(origin) + [None] * (len(lines) - len(origin))
    kept = [k for k, line in enumerate(lines) if line.strip() or (k and lines[k - 1].strip())]
    return "\n".join(lines[k] for k in kept) + "\n", [origin[k] for k in kept] + [None]


def render(src):
    """The highlighted lines of the mu; the highlighted lines of the Python
    with the helpers folded; for each of those, the mu line it comes from
    (1-based) or None; the whole Python, which Copy copies; and an error or
    None."""
    mu = lines_of(src, MU)
    try:
        code, origin = transpile(src, mapped=True)
    except MuError as err:
        return mu, [], [], "", str(err)
    except Exception as err:  # not a MuError: a fault in mu, shown as it is
        return mu, [], [], "", f"{type(err).__name__}: {err}"
    try:
        short, origin_short = folded(code, origin)
    except SyntaxError:  # the Python does not parse: show it all
        short, origin_short = code, origin
    short, origin_short = single(short, origin_short)
    py = lines_of(short.rstrip("\n"), PY)
    return mu, py, origin_short[: len(py)], code, None


# ---- running ----

FILE = "<mu>"  # the program's filename in a traceback
LIMIT = 5.0    # seconds a run may take


class TimeUp(BaseException):
    """Raised in the program when its time is up: a BaseException, so an
    `except Exception` in the program does not catch it."""


# The page waits on a run, so a run not done after LIMIT seconds is
# stopped: at each jump back, a loop's, and each call, a callback looks at
# the clock. sys.monitoring costs a run about twice its time, where a
# sys.settrace function costs four times.
MON = sys.monitoring
TOOL = 3
MON.use_tool_id(TOOL, "mu playground")
DEADLINE = [0.0]
STEPS = [0]


def tick(*_):
    STEPS[0] += 1
    if STEPS[0] & 4095 == 0 and time.monotonic() > DEADLINE[0]:
        raise TimeUp


MON.register_callback(TOOL, MON.events.JUMP, tick)
MON.register_callback(TOOL, MON.events.PY_START, tick)


def run(src):
    """Run the mu as `mu FILE` would: what it printed; the traceback of what
    it raised, or None; the mu line that raised, or None; and the
    milliseconds it took. deep, which runs a memo on a thread with a big
    stack, calls it here: Pyodide has no threads."""
    out = io.StringIO()
    linecache.cache[FILE] = (len(src), None, src.splitlines(True), FILE)
    try:
        helpers, program = compiled(src, FILE)
    except MuError as err:
        return "", str(err), None, 0
    ns = {"__name__": "__main__", "__file__": FILE, **BUILTINS}
    DEADLINE[0] = time.monotonic() + LIMIT

    stdin, limit = sys.stdin, sys.getrecursionlimit()
    start = time.monotonic()
    err = line = None
    try:
        with redirect_stdout(out), redirect_stderr(out):
            sys.stdin = io.StringIO()  # input() gets EOFError, not a browser prompt
            exec(helpers, ns)
            if "deep" in ns:
                ns["deep"] = lambda fn: fn()
            MON.set_events(TOOL, MON.events.JUMP | MON.events.PY_START)
            try:
                exec(program, ns)
            finally:
                MON.set_events(TOOL, 0)
    except SystemExit as e:
        if e.code not in (None, 0):
            err = f"SystemExit: {e.code}"
    except BaseException as e:
        # the traceback from the program on, as `mu FILE` shows it
        tb = e.__traceback__
        while tb and tb.tb_frame.f_code.co_filename not in (FILE, "<mu helpers>"):
            tb = tb.tb_next
        err = "".join(traceback.format_exception(type(e), e, tb)).rstrip()
        if isinstance(e, TimeUp):
            err = f"Stopped after {LIMIT:g} seconds: is there a loop that does not end?"
        t = tb
        while t:
            if t.tb_frame.f_code.co_filename == FILE:
                line = t.tb_lineno
            t = t.tb_next
    finally:
        sys.stdin = stdin
        sys.setrecursionlimit(limit)
    return out.getvalue(), err, line, round((time.monotonic() - start) * 1000)
