"""The emitter and transpile: the parsed statements as one Python file."""

import ast
import os
import textwrap
from pathlib import Path

from . import helpers as _helpers
from .lexer import MuError, PRIMED, Reprime
from .names import DOC, assigned, bound, children, docstring, is_memo, ret_name, yields
from .helpers import RUNTIME, _HERE, helper_of, library
from .parser import Parser, SIDES


class Emitter:
    """Writes Python. A block's last value goes through the format string
    `last`: "return {}" in a def, something else at the REPL's top level.
    A nested def that assigns a name an enclosing def binds gets `nonlocal`.
    Inside a class body (`method`), a def directly under it is a method."""

    def __init__(self, at_line=None):
        self.lines = []
        self.origin = []  # the mu line each output line comes from, or None
        self.at_line = at_line or {}
        self.src_line = None
        self.fresh = 0
        self.method = False  # inside a class body: a def is a method
        self.scopes = []  # names bound by each enclosing def
        self.rets = []  # the ret name of each enclosing def, or None
        self.grids = False  # some def wraps a parameter in Grid

    def out(self, ind, s):
        self.lines.append("    " * ind + s)
        self.origin.append(self.src_line)

    def block(self, stmts, ind, returns=False):
        for k, s in enumerate(stmts):
            self.stmt(s, ind, returns if k == len(stmts) - 1 else False)

    def stmt(self, s, ind, last):
        self.src_line = self.at_line.get(id(s), self.src_line)
        kind = s[0]
        if kind == "def":
            self.def_(s, ind)
        elif kind == "class":
            self.class_(s, ind)
        elif kind == "memo":
            _, name, params, cases = s
            self.decorators(s, ind)
            self.out(ind, "@cache")
            self.out(ind, f"def {name}({', '.join(params)}):")
            for guard, val in cases:
                if guard is None:
                    self.out(ind + 1, f"return {val}")
                else:
                    self.out(ind + 1, f"if {guard}:")
                    self.out(ind + 2, f"return {val}")
        elif kind == "for":
            _, tgt, it, body, other = s
            self.out(ind, f"for {tgt} in {it}:")
            self.block(body, ind + 1)
            self.loop_else(other, ind)
        elif kind == "while":
            self.out(ind, f"while {s[1]}:")
            self.block(s[2], ind + 1)
            self.loop_else(s[3], ind)
        elif kind == "if":
            _, arms, other = s
            for k, (cond, body) in enumerate(arms):
                self.src_line = self.at_line.get(id(body), self.src_line)
                self.out(ind, f"{'if' if k == 0 else 'elif'} {cond}:")
                self.block(body, ind + 1, returns=last)
            self.loop_else(other, ind, returns=last)
        elif kind == "with":
            self.out(ind, f"with {s[1]}:")
            self.block(s[2], ind + 1, returns=last)
        elif kind == "try":
            self.try_(s, ind, last)
        elif kind == "raise":
            self.out(ind, "raise" if s[1] is None else f"raise {s[1]}")
        elif kind in ("global", "nonlocal"):
            self.out(ind, f"{kind} {s[1]}")
        elif kind == "annassign":
            _, lhs, t, val = s
            self.out(ind, f"{lhs}: {t}" + ("" if val is None else f" = {val}"))
        elif kind == "assign":
            self.out(ind, f"{s[1]} {s[2]} {s[3]}")
            if getattr(s[1], "convert", None):
                self.out(ind, s[1].convert)
        elif kind == "return":
            val = s[1] if s[1] is not None else (self.rets or [None])[-1]
            self.out(ind, "return" if val is None else f"return {val}")
        elif kind in ("break", "continue", "pass"):
            self.out(ind, kind)
        elif kind in ("import", "push"):
            self.out(ind, "pass" if s[1] is None else s[1])  # None: a mu import
        elif kind == "yield":
            self.out(ind, "yield" if s[1] is None else f"yield {s[1]}")
        elif kind == "del":
            self.out(ind, f"del {s[1]}")
        elif kind == "assert":
            parts = getattr(s[1], "cmpparts", None)
            if parts:
                # both sides are evaluated once, so the message on a fail
                # shows the values the assert saw, not a second run of them
                lhs, op, rhs = parts
                self.out(ind, f"_l, _r = {lhs}, {rhs}")
                tail = "" if op == "==" else f' + "\\nop   : {op}"'
                self.out(ind, f"assert _l {op} _r, {SIDES}{tail}")
            else:
                self.out(ind, f"assert {s[1]}")
        elif kind == "expr":
            if not last and DOC.match(s[1]) and "\n" in s[1]:
                self.out(ind, docstring(s[1], ind))
            else:
                self.out(ind, last.format(s[1]) if last else s[1])
        elif kind == "tail" and last:
            # the value of `int(a) = x`, wanted only as a block's last line
            self.out(ind, last.format(s[1]))
        elif kind == "foldblock":
            self.foldblock(s, ind, last)
        elif kind == "assign_fold":
            _, lhs, op, head, body = s[:5]
            self.foldblock(("foldblock", *head, body), ind, f"{lhs} {op} {{}}")

    def try_(self, s, ind, last):
        """A try returns the last line of its handlers and its else; of its
        body too when there is no else, which would run after it."""
        _, body, handlers, other, final = s
        self.out(ind, "try:")
        self.block(body, ind + 1, returns=False if other else last)
        for head, b in handlers:
            self.src_line = self.at_line.get(id(b), self.src_line)
            self.out(ind, f"except {head}:" if head else "except:")
            self.block(b, ind + 1, returns=last)
        self.loop_else(other, ind, returns=last)
        if final:
            self.src_line = self.at_line.get(id(final), self.src_line)
            self.out(ind, "finally:")
            self.block(final, ind + 1)

    def loop_else(self, other, ind, returns=False):
        if other:
            self.src_line = self.at_line.get(id(other), self.src_line)
            self.out(ind, "else:")
            self.block(other, ind + 1, returns=returns)

    def decorators(self, s, ind):
        """The `@` lines of a def or a memo, each mapped to its own mu line."""
        line = self.src_line
        for at, d in getattr(s, "decorators", ()):
            self.src_line = at
            self.out(ind, f"@{d}")
        self.src_line = line

    def class_(self, s, ind):
        """A class: its defs are methods, given a `self`; a def nested in a
        method is a plain function. Methods are set one blank line apart."""
        _, name, base, body = s
        self.decorators(s, ind)
        self.out(ind, f"class {name}({base}):" if base else f"class {name}:")
        was, self.method = self.method, True
        for k, b in enumerate(body):
            if k and (b[0] in ("def", "memo") or body[k - 1][0] in ("def", "memo")):
                self.out(0, "")
            self.stmt(b, ind + 1, False)
        if not body:
            self.out(ind + 1, "pass")
        self.method = was

    def def_(self, s, ind):
        """A def. A method or a top-level function wraps a `[[T]]` parameter
        in Grid only when its body may index it by a pair: the def is
        written with each such parameter wrapped, its Python is read, and
        when a parameter turns out to need no Grid it is written again."""
        grids = []
        if not self.scopes:
            grids = [p for p, t in s[2] if t and t.startswith("list[list[")]
        if grids:
            at, fresh, line = len(self.lines), self.fresh, self.src_line
            self.def_as(s, ind, grids)
            kept = pair_indexed(self.lines[at:], dict(s[2]), grids) if _helpers.LEAN else grids
            if kept != grids:
                del self.lines[at:], self.origin[at:]
                self.fresh, self.src_line = fresh, line
                self.def_as(s, ind, kept)
            self.grids = self.grids or bool(kept)
        else:
            self.def_as(s, ind, grids)

    def def_as(self, s, ind, grids):
        _, name, params, ret, body = s[:5]
        top = not self.scopes  # a method, or a top-level function
        names = {p for p, _ in params}
        marks = {d for _, d in getattr(s, "decorators", ())}
        first = "cls" if "classmethod" in marks else "self"
        # a staticmethod takes no object, a classmethod takes the class
        hidden = getattr(name, "hidden", False)  # a block lambda's def
        sig = [first] * (self.method and top and not hidden and "staticmethod" not in marks)
        sig += [param(p, t) for p, t in params]
        arrow = f" -> {ret}" if ret else ""
        self.decorators(s, ind)
        if is_memo(s):
            self.out(ind, "@cache")
        word = "async def" if getattr(name, "is_async", False) else "def"
        self.out(ind, f"{word} {name}({', '.join(sig)}){arrow}:")
        if self.scopes:
            shared = assigned(body) & set().union(*self.scopes) - names
            if shared:
                self.out(ind + 1, f"nonlocal {', '.join(sorted(shared))}")
        for p in grids:
            self.out(ind + 1, f"_in_{p}, {p} = {p}, Grid({p})")
            self.out(ind + 1, f"_w_{p} = {p}")
        if grids:
            # the rows go back into the caller's list, so an in-place
            # sort, reverse or append on the grid reaches the caller
            self.out(ind + 1, "try:")
            ind += 1
        self.scopes.append(names | bound(body))
        res = ret_name(body)
        self.rets.append(res)
        # a def typed `-> none`, and __init__, return nothing on their own
        quiet = res or ret == "None" or name == "__init__" or yields(body)
        returns = False if quiet else "return {}"
        if top and any(is_memo(b) for b in body):
            # memo recursion can run 10^4+ deep: evaluate on a big stack
            self.out(ind + 1, "def run():")
            shared = assigned(body) & names
            if shared:
                self.out(ind + 2, f"nonlocal {', '.join(sorted(shared))}")
            self.block(body, ind + 2, returns=returns)
            if res:
                self.out(ind + 2, f"return {res}")
            if yields(body):
                # run is a generator: exhaust it on the big stack, then
                # yield its items from here
                self.out(ind + 1, "yield from deep(lambda: list(run()))")
            else:
                self.out(ind + 1, "return deep(run)")
        else:
            self.block(body, ind + 1, returns=returns)
            if res:
                self.out(ind + 1, f"return {res}")
        self.scopes.pop()
        self.rets.pop()
        if grids:
            self.out(ind, "finally:")
            for p in grids:
                self.out(ind + 1, f"_in_{p}[:] = _w_{p}")

    def foldblock(self, s, ind, last):
        _, op, start, tgt, it, where, body = s
        if not body or body[-1][0] != "expr":
            raise MuError(f"the last line of a {op} for block must be a value")
        self.fresh += 1
        acc = "acc" if self.fresh == 1 else f"acc{self.fresh}"
        if start is None:
            start = "0" if op in ("sum", "count") else "None"
        self.out(ind, f"{acc} = {start}")
        self.out(ind, f"for {tgt} in {it}:")
        if where:
            self.out(ind + 1, f"if not ({where}):")
            self.out(ind + 2, "continue")
        self.block(body[:-1], ind + 1)
        val = body[-1][1]
        if op == "sum":
            self.out(ind + 1, f"{acc} += {val}")
        elif op == "count":
            self.out(ind + 1, f"{acc} += bool({val})")
        elif start == "None":
            self.out(ind + 1, f"{acc} = {val} if {acc} is None else {op}({acc}, {val})")
        else:
            self.out(ind + 1, f"{acc} = {op}({acc}, {val})")
        if last:
            self.out(ind, last.format(acc))


def param(p, t):
    """One parameter of a def's signature: `xs`, `xs: list[int]`, `by=None`,
    `reverse: bool = False`."""
    head = getattr(p, "star", "") + p
    head = head if t is None else f"{head}: {t}"
    d = getattr(p, "default", None)
    if d is None:
        return head
    return f"{head}={d}" if t is None else f"{head} = {d}"


def bound_anywhere(stmts):
    """Every name the whole file binds, def bodies and parameters included."""
    out = bound(stmts, params=True)
    for s in stmts:
        if s[0] == "def":
            out |= bound_anywhere(s[4])
        elif s[0] == "class":
            out |= bound_anywhere(s[3])
        for body in children(s):
            out |= bound_anywhere(body)
    return out


def spread(e):
    """e.origin with one entry per output line: an emitted string may hold
    a newline of its own (the blank line after the globals)."""
    out = []
    for line, o in zip(e.lines, e.origin):
        out += [o] * (line.count("\n") + 1)
    return out


def transpile(src, mapped=False, path=None, library=True, lean=True):
    """The Python for a mu file. With mapped, also a list with one entry per
    output line: the mu line it comes from, or None for a pasted helper.
    path is the file's own, where its mu imports are looked for first.
    With library=False, no profile helper is pasted, only the language's
    own: the Python of a library module is the same in every process.
    With lean=False, every `[[T]]` parameter is wrapped in Grid, also one
    the body never indexes by a pair: the Python then has one shape
    whatever the body reads (the IDE compares two such Pythons)."""
    _HERE.append(str(Path(path).resolve().parent) if path else os.getcwd())
    kept = _helpers.HELPERS, _helpers.LEAN
    if not library:
        _helpers.HELPERS = dict(RUNTIME)
    _helpers.LEAN = lean
    try:
        return _transpile(src, mapped)
    finally:
        _helpers.HELPERS, _helpers.LEAN = kept
        _HERE.pop()


def _transpile(src, mapped):
    p, tops = parsed(src, Parser.program)
    if any(t and t.startswith("list[list[") for d in grid_defs(tops) for _, t in d[2]):
        p.need(helper="Grid")
    # a helper passed by name, `sort(ds, by=even)`, is pasted like one called,
    # unless the file binds that name itself
    for name in sorted(p.file.bare - bound_anywhere(p.file.globals + tops + p.file.script)):
        p.need(helper=p.file.native.get(name, name))
    e = Emitter(at_line=p.file.at_line)
    for g in p.file.globals:
        e.stmt(g, 0, False)
    if p.file.globals and tops:
        e.out(0, "\n")
    for k, d in enumerate(tops):
        if k:
            e.out(0, "\n")
        e.stmt(d, 0, False)
    script = Emitter(at_line=p.file.at_line)
    for k, st in enumerate(p.file.script):
        # a def or class among the script's lines is set apart, as above
        kinds = {st[0], p.file.script[k - 1][0]} if k else set()
        if kinds & {"def", "class"}:
            script.out(0, "\n")
        script.stmt(st, 0, False)
    parts = [p.file.docstring] if p.file.docstring else []
    if p.file.imports:
        parts.append("\n".join(sorted(p.file.imports)))
    if p.file.memo_used:
        parts.append("sys.setrecursionlimit(1 << 20)")
    # two mu modules may paste the same library helper: once is enough;
    # Grid is pasted only when a def kept a parameter wrapped
    helpers = [h for h in p.file.helpers if h != "Grid" or e.grids or script.grids]
    parts += list(dict.fromkeys(helper_of(h).source for h in helpers))
    origins = [[None] * (part.count("\n") + 1) for part in parts]
    if e.lines or not p.file.script:  # a file of only a script has no defs part
        parts.append("\n".join(e.lines))
        origins.append(spread(e) or [None])
    if p.file.script:
        parts.append("\n".join(script.lines))
        origins.append(spread(script))
    code = "\n\n\n".join(parts) + "\n"
    if not mapped:
        return code
    origin = []
    for k, o in enumerate(origins):
        if k:
            origin += [None, None]  # the two blank lines between parts
        origin += o
    return code, origin


def parsed(src, run, primes=frozenset(), strings=frozenset()):
    """(parser, run(parser)) for src. A string `f'...'` met where f is bound
    is read as a prime instead: the file is tokenized again with that `'`
    split out, and parsed again. If that reading fails, the string stays a
    string. A prime left outside a value side of `=` is an error."""
    while True:
        p = Parser(src, primes, strings)
        try:
            out = run(p)
        except Reprime as again:
            try:
                return parsed(src, run, primes | {again.at}, strings)
            except MuError:
                strings |= {again.at}
                continue
        left = repr((out, p.file.globals, p.file.script))
        for name, line in p.file.primed.items():
            if PRIMED + name in left:
                raise MuError(
                    f"line {line}: `{name}'` marks a name bound again;"
                    " it goes on a value side of `=`"
                )
        return p, out


# builtins that read a list of rows and index nothing by a pair
READS_ROWS = {"len", "enumerate", "sorted", "reversed", "zip", "iter", "list", "tuple", "sum", "min", "max",
              "any", "all", "bool", "print", "id"}
INT_OPS = (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Mod, ast.Pow, ast.LShift, ast.RShift, ast.BitOr,
           ast.BitXor, ast.BitAnd)


def pair_indexed(lines, types, grids):
    """Of the grid parameters of the def in `lines` (its Python, each grid
    wrapped), those the body may index by a pair, so those that stay
    wrapped. A grid needs no Grid when every use of it is one that a plain
    list of rows serves the same way: a loop over it, a method call on it,
    a call of a builtin that only reads it, a test, a return, a slice, or
    an index that is an integer for certain. Any other use keeps the Grid
    (the grid handed to a helper, or given a second name), and so does a
    def this cannot read."""
    try:
        fn = ast.parse(textwrap.dedent("\n".join(lines))).body[0]
        body = next(n for n in fn.body if isinstance(n, ast.Try)).body
    except (SyntaxError, StopIteration, IndexError):
        return list(grids)
    parent = {c: n for b in body for n in ast.walk(b) for c in ast.iter_child_nodes(n)}
    ints = int_names(fn, body, types)

    def plain_use(name):
        up = parent.get(name)
        if isinstance(up, ast.Subscript) and up.value is name:
            return isinstance(up.slice, ast.Slice) or is_int(up.slice, ints)
        if isinstance(up, (ast.For, ast.comprehension)):
            return up.iter is name
        if isinstance(up, ast.Call):
            return isinstance(up.func, ast.Name) and up.func.id in READS_ROWS and name in up.args
        if isinstance(up, ast.Attribute):
            return isinstance(parent.get(up), ast.Call) and parent[up].func is up
        if isinstance(up, (ast.If, ast.While, ast.IfExp)):
            return up.test is name
        return isinstance(up, (ast.Return, ast.BoolOp, ast.Compare)) or (
            isinstance(up, ast.UnaryOp) and isinstance(up.op, ast.Not)
        )

    uses = [n for b in body for n in ast.walk(b) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)]
    return [g for g in grids if not all(plain_use(n) for n in uses if n.id == g)]


def is_int(e, ints):
    """True when the expression is an integer for certain, given the names
    known to hold only integers."""
    if isinstance(e, ast.Constant):
        return type(e.value) is int
    if isinstance(e, ast.Name):
        return e.id in ints
    if isinstance(e, ast.UnaryOp):
        return isinstance(e.op, (ast.USub, ast.UAdd, ast.Invert)) and is_int(e.operand, ints)
    if isinstance(e, ast.BinOp):
        return isinstance(e.op, INT_OPS) and is_int(e.left, ints) and is_int(e.right, ints)
    if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and not e.keywords:
        if e.func.id in ("len", "int", "ord"):
            return True
        if e.func.id in ("min", "max", "abs"):
            return (len(e.args) > 1 or e.func.id == "abs") and all(is_int(a, ints) for a in e.args)
    return False


def int_names(fn, body, types):
    """The names of a def that hold only integers: a parameter typed int, a
    loop variable over a range, the index of an enumerate, the items of a
    row of a `[[int]]` parameter, and a name whose every assignment is an
    integer expression. A name bound in any other way is left out."""
    binds = {}  # name -> the expressions it is bound to; None for a binding not read here

    def bind(target, value):
        if isinstance(target, ast.Name):
            binds.setdefault(target.id, []).append(value)
        elif isinstance(target, (ast.Tuple, ast.List)):
            values = value.elts if isinstance(value, (ast.Tuple, ast.List)) else []
            for k, t in enumerate(target.elts):
                bind(t, values[k] if len(values) == len(target.elts) else None)
        elif isinstance(target, ast.Starred):
            bind(target.value, None)

    def loop(target, it):
        call = it.func.id if isinstance(it, ast.Call) and isinstance(it.func, ast.Name) else None
        if call == "range":
            bind(target, ast.Constant(0))
        elif call == "enumerate" and isinstance(target, ast.Tuple) and len(target.elts) == 2:
            bind(target.elts[0], ast.Constant(0))
            bind(target.elts[1], None)
        elif isinstance(it, ast.Name) and types.get(it.id) == "list[list[int]]" and isinstance(target, ast.Tuple):
            for t in target.elts:
                bind(t, ast.Constant(0) if isinstance(t, ast.Name) else None)
        else:
            bind(target, None)

    for a in fn.args.args:
        binds.setdefault(a.arg, []).append(ast.Constant(0) if types.get(a.arg) == "int" else None)
    for n in (n for b in body for n in ast.walk(b)):
        if isinstance(n, ast.Assign):
            for t in n.targets:
                bind(t, n.value)
        elif isinstance(n, ast.AugAssign):
            bind(n.target, n.value if isinstance(n.op, INT_OPS) else None)
        elif isinstance(n, (ast.AnnAssign, ast.NamedExpr)):
            bind(n.target, n.value)
        elif isinstance(n, (ast.For, ast.AsyncFor, ast.comprehension)):
            loop(n.target, n.iter)
        elif isinstance(n, ast.arg):
            binds.setdefault(n.arg, []).append(None)
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            binds.setdefault(n.name, []).append(None)
        elif isinstance(n, ast.alias):
            binds.setdefault((n.asname or n.name).split(".")[0], []).append(None)
        elif isinstance(n, ast.ExceptHandler) and n.name:
            binds.setdefault(n.name, []).append(None)
        elif isinstance(n, ast.withitem) and n.optional_vars is not None:
            bind(n.optional_vars, None)
        elif isinstance(n, (ast.Global, ast.Nonlocal)):
            for name in n.names:
                binds.setdefault(name, []).append(None)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Del):
            binds.setdefault(n.id, []).append(None)
    # the largest set that agrees with itself: start from every name bound
    # only to expressions, drop a name while one of its expressions is no integer
    ints = {name for name, values in binds.items() if None not in values}
    while True:
        out = {name for name in ints if not all(is_int(v, ints) for v in binds[name])}
        if not out:
            return ints
        ints -= out


def grid_defs(stmts):
    """The defs that take grids: top-level defs and the methods of classes."""
    out = []
    for s in stmts:
        if s[0] == "def":
            out.append(s)
        elif s[0] == "class":
            out += [b for b in s[3] if b[0] == "def"]
    return out


def compile_stmts(src, last="_ = {}"):
    """Top-level statements to Python, for the REPL: (imports, helpers, code).
    The value of a final expression goes through `last`."""
    p, stmts = parsed(src, Parser.statements)
    for key in p.file.native.values():  # the REPL defines what it imports at once
        p.need(helper=key)
    if any(t and t.startswith("list[list[") for d in grid_defs(stmts) for _, t in d[2]):
        p.need(helper="Grid")
    e = Emitter()
    e.block(stmts, 0, returns=last)
    helpers = [h for h in p.file.helpers if h != "Grid" or e.grids]
    return sorted(p.file.imports), helpers, "\n".join(e.lines) + "\n"


# formatter
