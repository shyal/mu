"""A buffer from Python to mu or back, as a person wrote it: for an
editor where two people share one buffer and each may write in either
language (fangcram's language menu), so a conversion must not cost either
of them what the other wrote. The compilers alone lose two things, and
this module keeps them:

keep_comments(code, translate): translate(code) with code's comments where
they were. transpile drops every comment, and a Python to mu translator
built on the syntax tree does too. Each comment is swapped for a marker
statement, `MU_COMMENT_<k>()`, that a translator carries through like any
call, and is put back where its marker comes out: a whole-line comment at
the marker's indent, a trailing one at the end of the line above it.
ValueError when the translator dropped a marker.

without_helpers(py): Python that came from mu without what mu pasted into
it, each helper exactly as HELPERS has it (`class Rec`, which a mu dict
is), and each Rec(...) as the dict Python writes: Rec() is {}, Rec({...})
is {...}, Rec(x) is dict(x). mu pastes them again when it compiles, so
mu -> Python -> mu gives back the mu.

check(code): MuError or SyntaxError when code does not parse, mu when it
opens with `# mu`, else Python: a shared buffer is replaced only by code
that parses."""

import ast
import io
import re
import tokenize

try:
    from . import HELPERS, transpile
except ImportError:  # the one-file build (mulang.py beside this file)
    from mulang import HELPERS, transpile

MARK = "MU_COMMENT_{}()"
MARK_LINE = re.compile(r"^(\s*)MU_COMMENT_(\d+)\(\)\s*$")
HEADER = re.compile(r"^# mu\b")
# a header that goes on a block of its own statement: nothing fits between
CONTINUES = {"else", "elif", "except", "finally"}


def keep_comments(code, translate):
    marked, comments = mark(code)
    return restore(translate(marked), comments)


def check(code):
    py = transpile(code) if HEADER.match(code) else code
    compile(py, "<buffer>", "exec")


# Python that came from mu


def without_helpers(py):
    """py without the top-level helpers mu pastes (each exactly as mu
    writes it), and each Rec(...) as the dict Python writes."""
    try:
        tree = ast.parse(py)
    except SyntaxError:
        return py  # the converter says what is wrong
    lines = py.splitlines(keepends=True)
    drop = set()
    for node in tree.body:
        name = getattr(node, "name", None)
        helper = HELPERS.get(name)
        if helper is None:
            continue
        try:
            same = ast.dump(ast.parse(helper.source).body[0]) == ast.dump(node)
        except SyntaxError:
            same = False
        if same:
            first = min([node.lineno] + [d.lineno for d in node.decorator_list])
            drop.update(range(first - 1, node.end_lineno))
    py = "".join(ln for k, ln in enumerate(lines) if k not in drop).lstrip("\n")
    if "Rec" in bound_names(ast.parse(py)):
        return py  # a Rec of the file's own
    # a Rec with no Rec inside it, one at a time: offsets move as they go
    while True:
        try:
            tree = ast.parse(py)
        except SyntaxError:
            return py
        node = next((n for n in ast.walk(tree) if innermost_rec(n)), None)
        if node is None:
            return py
        py = replace(py, node, unrec(node, py))


def bound_names(tree):
    """The names the file binds at its top: defs, classes, assignments, imports."""
    out = set()
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.add(n.name)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            out |= {(a.asname or a.name).split(".")[0] for a in n.names}
        else:
            out |= {t.id for t in ast.walk(n) if isinstance(t, ast.Name) and isinstance(t.ctx, ast.Store)}
    return out


def is_rec(n):
    return isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "Rec"


def innermost_rec(n):
    return is_rec(n) and not any(is_rec(m) for m in ast.walk(n) if m is not n)


def unrec(node, py):
    """Rec() is {}, Rec({...}) is {...}, Rec(x) is dict(x)."""
    if not node.args and not node.keywords:
        return "{}"
    if len(node.args) == 1 and not node.keywords and isinstance(node.args[0], (ast.Dict, ast.DictComp)):
        return ast.get_source_segment(py, node.args[0])
    return "dict" + ast.get_source_segment(py, node)[len("Rec") :]


def replace(py, node, text):
    lines = py.splitlines(keepends=True)
    offsets = [0]
    for ln in lines:
        offsets.append(offsets[-1] + len(ln.encode()))
    raw_ = py.encode()
    start = offsets[node.lineno - 1] + node.col_offset
    end = offsets[node.end_lineno - 1] + node.end_col_offset
    return (raw_[:start] + text.encode() + raw_[end:]).decode()


# comments through the converters


class Logical:
    """One statement line of the source: its first and last row, its
    indent, its first word and the open blocks' indents where it starts."""

    def __init__(self, start, indent, word, stack):
        self.start, self.end, self.indent, self.word, self.stack = start, start, indent, word, stack


def scan(code):
    """The statement lines of code and its comments, (row, col, text), the
    `# mu` header left out. Python's tokenizer reads mu as well: the two
    share their tokens."""
    logical, comments, stack, cur = [], [], [0], None
    for t in tokenize.generate_tokens(io.StringIO(code).readline):
        kind = t.type
        if kind == tokenize.INDENT:
            stack.append(len(t.string.expandtabs()))
        elif kind == tokenize.DEDENT:
            stack.pop()
        elif kind == tokenize.COMMENT:
            if not (t.start[0] == 1 and HEADER.match(t.string)):
                comments.append((t.start[0], t.start[1], t.string))
        elif kind == tokenize.NEWLINE:
            if cur:
                cur.end = t.start[0]
            cur = None
        elif kind in (tokenize.NL, tokenize.ENDMARKER):
            pass
        elif cur is None:
            cur = Logical(t.start[0], t.start[1], t.string, list(stack))
            logical.append(cur)
    return logical, comments


def slot(prev, nxt, want):
    """The indent a statement between prev and nxt (statement lines, None at
    an end of the file) can have, nearest to want."""
    if prev is None:
        return nxt.indent if nxt else 0
    if nxt is not None and nxt.indent > prev.indent:
        return nxt.indent  # prev opens a block: the statement is its first
    floor = nxt.indent if nxt is not None else 0
    levels = [i for i in prev.stack + [prev.indent] if i >= floor]
    if nxt is not None and nxt.word in CONTINUES:
        levels = [i for i in levels if i > nxt.indent]
    if not levels:
        return None
    return min(levels, key=lambda i: (abs(i - want), -i))


def mark(code):
    """code with each comment a marker statement on a line of its own, and
    the comments, {k: (text, trailing)}. A trailing comment's marker goes
    under its statement, a whole-line comment's where the comment was, at
    the nearest indent a statement can have there. One inside brackets
    trails its statement; one on or under a decorator goes above the
    decorators."""
    try:
        logical, found = scan(code)
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return code, {}  # the converter says what is wrong
    if not found:
        return code, {}
    before, after, cut, comments = {}, {}, {}, {}

    def following(s):
        return next((x for x in logical if x.start > s.end), None)

    def above_decorators(s):
        """The first of the decorators s is one of, or is under."""
        k = logical.index(s)
        while k > 0 and logical[k - 1].word == "@":
            k -= 1
        return logical[k]

    for k, (row, col, text) in enumerate(found):
        cut[row] = col
        inside = next((s for s in logical if s.start <= row <= s.end), None)
        prev = next((s for s in reversed(logical) if s.end < row), None)
        if inside is not None and inside.word != "@":
            trailing, at_row, where = True, inside.end, after
            at = slot(inside, following(inside), inside.indent)
        else:
            if inside is not None or (prev is not None and prev.word == "@"):
                first = above_decorators(inside or prev)
                row, col = first.start, first.indent
            prev = next((s for s in reversed(logical) if s.end < row), None)
            nxt = next((s for s in logical if s.start >= row), None)
            trailing, at_row, where = False, row, before
            at = slot(prev, nxt, col)
        comments[k] = (text, trailing)
        where.setdefault(at_row, []).append(" " * (at or 0) + MARK.format(k))
    out = []
    for row, ln in enumerate(code.split("\n"), 1):
        out += before.get(row, [])
        if row in cut:
            ln = ln[: cut[row]].rstrip()
            if ln.strip():
                out.append(ln)
        else:
            out.append(ln)
        out += after.get(row, [])
    return "\n".join(out), comments


def restore(out, comments):
    """The converted code with each marker its comment again: a whole-line
    comment at the marker's indent, a trailing one at the end of the code
    line above it. A block left with nothing but comments gets a `pass`."""
    if not comments:
        return out
    rows = []  # [kind, text, indent]: kind "code", "other" (blank or comment) or "mark"
    seen = set()
    for ln in out.split("\n"):
        m = MARK_LINE.match(ln)
        if not m or int(m.group(2)) not in comments:
            s = ln.strip()
            rows.append(["code" if s and not s.startswith("#") else "other", ln, len(ln) - len(ln.lstrip())])
            continue
        k, indent = int(m.group(2)), len(m.group(1))
        seen.add(k)
        text, trailing = comments[k]
        code_above = next((r for r in reversed(rows) if r[0] == "code"), None)
        if trailing and code_above is not None:
            code_above[1] = code_above[1].rstrip() + "  " + text
            rows.append(["mark", None, indent])
        else:
            rows.append(["mark", " " * indent + text, indent])
    lost = [comments[k][0] for k in sorted(set(comments) - seen)]
    if lost:
        raise ValueError(f"the converter dropped {len(lost)} comment(s), the first: {lost[0]}")
    lines = []
    for i, (kind, text, indent) in enumerate(rows):
        if text is not None:
            lines.append(text)
        if kind != "mark":
            continue
        rest = [r for r in rows[i + 1 :] if r[0] != "other"]
        if rest and rest[0][0] == "mark":
            continue  # the run of markers goes on
        run = i
        while run > 0 and rows[run - 1][0] != "code":
            run -= 1
        first = next(r for r in rows[run : i + 1] if r[0] == "mark")
        above = rows[run - 1] if run > 0 else None
        below = rest[0] if rest else None
        if above is not None and above[2] < first[2] and (below is None or below[2] < first[2]):
            lines.append(" " * first[2] + "pass")  # the markers were the block
    return "\n".join(lines)
