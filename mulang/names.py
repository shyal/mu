"""Functions over Python syntax trees: the names a statement binds and reads."""

import ast
import re
import symtable

from .lexer import MuError, NAME, Py


def bound_fill(target, rhs):
    """rhs, with the target bound to the dict when rhs is a default dict
    fill that reads the target, a name: `D = {:int: a = D[a - 1] + 1 for a
    in xs}` is `D = _stored(pairs=((a, D[a - 1] + 1) for a in xs), d=(D :=
    defaultdict(int)))`. The pairs come first, so the iterable of the first
    `for` reads the D from before the line, as in a Python comprehension,
    and the items read the new dict: `cnt = {:int: x += 1 for x in cnt}`."""
    if not rhs.filling or not NAME.fullmatch(target):
        return rhs
    helper, d, pairs, fn = rhs.filling
    if target not in NAME.findall(pairs):
        return rhs
    op = f", op={fn}" if fn else ""
    return Py(f"{helper}(pairs={pairs}, d=({target} := {d}){op})")


# names a mu file reads without binding them


def filled(lhs, rhs, line):
    """The right side of `targets = rhs`, one value per target, when rhs
    repeats (`[].., 0` is [], [], 0) or is one scalar literal for several
    targets (`a, b, c = 0` is 0, 0, 0). Each copy is its own value: the
    lists of `[]..` are not the same list."""
    names = split_top(lhs) if not lhs.endswith(",") else [lhs]
    if rhs.repeats:
        if any(n.strip().startswith("*") for n in names):
            raise MuError(f"line {line}: a repeat `x..` cannot fill a starred target")
        values = [v for v, c in rhs.repeats for _ in range(c)]
        if len(values) != len(names):
            raise MuError(f"line {line}: {len(names)} names, {len(values)} values")
        return Py(", ".join(values))
    if len(names) > 1 and scalar(rhs):
        return Py(", ".join([rhs] * len(names)))
    return rhs


def scalar(text):
    """Whether text is a literal that Python cannot unpack: a number, inf,
    True, False or None, with a sign or not."""
    try:
        node = ast.parse(text.strip(), mode="eval").body
    except SyntaxError:
        return False
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        node = node.operand
    if isinstance(node, ast.Name):
        return node.id == "inf"
    return isinstance(node, ast.Constant) and not isinstance(node.value, (str, bytes))


def split_top(text):
    """Split at commas outside brackets."""
    parts, depth, cur = [], 0, ""
    for ch in text:
        depth += (ch in "([{") - (ch in ")]}")
        if ch == "," and depth == 0:
            parts.append(cur.strip())
            cur = ""
        else:
            cur += ch
    return parts + [cur.strip()]


CONVERT = re.compile(r"([A-Za-z_][\w.]*)\(([A-Za-z_]\w*)\)")


def converted(lhs):
    """`int(a), b = ...` assigns a and b, then passes a through int. The
    left side comes back as `a, b`, with the second line in `convert`."""
    parts = split_top(lhs)
    calls = [(p, CONVERT.fullmatch(p)) for p in parts]
    if " = " in lhs or not any(m for _, m in calls):
        return lhs
    out = Py(", ".join(m.group(2) if m else p for p, m in calls))
    names = ", ".join(m.group(2) for _, m in calls if m)
    out.convert = f"{names} = {', '.join(p for p, m in calls if m)}"
    return out


TARGETS = (ast.Name, ast.Tuple, ast.List, ast.Subscript, ast.Attribute, ast.Starred)


def computed(side, seen=None):
    """Whether one side of `=` is a value: an operation, a call, a
    comparison, anything Python could not assign to. With seen, the names
    bound so far, `x[::-1]` is a value too when x is not among them."""
    try:
        node = ast.parse(side.strip(), mode="eval").body
    except SyntaxError:
        return False
    if seen is not None and isinstance(node, (ast.Subscript, ast.Attribute)):
        while isinstance(node, (ast.Subscript, ast.Attribute)):
            node = node.value
        return isinstance(node, ast.Name) and node.id not in seen
    if isinstance(node, (ast.Tuple, ast.List)):
        # `max(s, t), nums[i] + s` is a value; `int(a), b` is two targets
        return any(not isinstance(e, TARGETS) and not conversion(e) for e in node.elts)
    return not isinstance(node, TARGETS)


def conversion(node):
    """Whether an item of a target list is a name in a one-argument
    function, `int(a)`: the name is assigned, then converted."""
    return (
        isinstance(node, ast.Call)
        and len(node.args) == 1
        and not node.keywords
        and isinstance(node.args[0], ast.Name)
        and CONVERT.fullmatch(ast.unparse(node)) is not None
    )


def free_names(side):
    """The names an expression reads, in the order they first appear. A name
    that is called is left out, and so is one the expression binds itself:
    the argument of a lambda, the variable of a comprehension."""
    found = []

    def visit(node, own):
        if isinstance(node, ast.Name):
            if node.id not in own:
                found.append((node.lineno, node.col_offset, node.id))
        elif isinstance(node, ast.Lambda):
            a = node.args
            args = a.posonlyargs + a.args + a.kwonlyargs + [a.vararg, a.kwarg]
            visit(node.body, own | {x.arg for x in args if x})
        elif isinstance(
            node, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)
        ):
            for gen in node.generators:
                visit(gen.iter, own)
                own = own | {
                    n.id for n in ast.walk(gen.target) if isinstance(n, ast.Name)
                }
                for cond in gen.ifs:
                    visit(cond, own)
            for part in ("elt", "key", "value"):
                if hasattr(node, part):
                    visit(getattr(node, part), own)
        else:
            for child in ast.iter_child_nodes(node):
                if not (
                    isinstance(node, ast.Call)
                    and child is node.func
                    and isinstance(child, ast.Name)
                ):
                    visit(child, own)

    visit(ast.parse(side.strip(), mode="eval").body, frozenset())
    return list(dict.fromkeys(name for _, _, name in sorted(found)))


def reads_of(stmt):
    """The names a def reads from outside itself, its nested defs included:
    what Python's symbol table marks free or global in it. Empty when the
    def does not compile, which the transpile then reports on its own."""
    from .emitter import Emitter  # imported here: that module imports this one
    e = Emitter()
    e.stmt(stmt, 0, False)
    try:
        table = symtable.symtable("\n".join(e.lines), "<mu>", "exec").get_children()[0]
    except SyntaxError:
        return frozenset()
    out = set()

    def walk(t, bound):
        own = {
            s.get_name()
            for s in t.get_symbols()
            if s.is_assigned() or s.is_parameter() or s.is_imported()
        }
        for s in t.get_symbols():
            if s.is_referenced() and s.get_name() not in own | bound:
                out.add(s.get_name())
        for c in t.get_children():
            walk(c, bound | own)

    walk(table, frozenset())
    return frozenset(out)


def imported(line):
    """The names an import line binds."""
    names = line.split(" import ")[-1] if line.startswith("from ") else line[7:]
    return {n.split(" as ")[-1].strip().split(".")[0] for n in names.split(",")}


def flat(node):
    """The statements one parsed line stands for: `a * b = pair` is two."""
    return node[1] if node[0] == "stages" else [node]


def iterable(it, wrap):
    """The Python iterable of a loop whose target was parsed by `target`."""
    if wrap == "range":
        return Py(f"range(len({it}))")
    if wrap == "enumerate":
        return Py(f"enumerate({it})")
    if wrap == "range_back":
        return Py(f"range(len({it}) - 1, -1, -1)")
    if wrap == "scan":
        return Py(f"accumulate({it})")
    if wrap == "enumerate_scan":
        return Py(f"enumerate(accumulate({it}))")
    if wrap == "enumerate_scan_back":
        return Py(f"zip(range(len({it}) - 1, -1, -1), accumulate(reversed({it})))")
    if wrap == "zip_scan":
        return Py(f"zip({it}, accumulate({it}))")
    if wrap == "enumerate_zip_scan":
        return Py(f"enumerate(zip({it}, accumulate({it})))")
    if wrap == "enumerate_zip_scan_back":
        return Py(
            f"zip(range(len({it}) - 1, -1, -1), reversed({it}), accumulate(reversed({it})))"
        )
    if wrap == "enumerate_back":
        return Py(f"zip(range(len({it}) - 1, -1, -1), reversed({it}))")
    return it


def one_target(lhs):
    """Whether lhs is one name, attribute or subscript."""
    try:
        e = ast.parse(lhs, mode="eval").body
    except SyntaxError:
        return False
    return isinstance(e, (ast.Name, ast.Attribute, ast.Subscript))


def rebound(rhs):
    """The names the expression rhs binds: the targets of its comprehensions,
    the arguments of its lambdas and the names of its `:=`."""
    try:
        tree = ast.parse(f"_ = {rhs}")
    except SyntaxError:
        return set()
    out = {n.arg for n in ast.walk(tree) if isinstance(n, ast.arg)}
    for n in ast.walk(tree.body[0].value):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            out.add(n.id)
    return out


def targets(lhs):
    """The plain names an assignment's left side binds: `a, b = c = ...`."""
    return {
        t for side in lhs.split(" = ") for t in split_top(side) if NAME.fullmatch(t)
    }


def assigned(stmts):
    """Plain names a block assigns with = or op=, not inside nested defs."""
    out = set()
    for s in stmts:
        if s[0] in ("assign", "annassign", "assign_fold"):
            out |= targets(s[1])
        for body in children(s):
            out |= assigned(body)
    return out


def bound(stmts, params=False):
    """Every name a block binds: assignments, loop targets, defs. With
    params, the parameters of every def too."""
    out = set()
    for s in stmts:
        if s[0] in ("assign", "annassign"):
            out |= targets(s[1])
        elif s[0] == "assign_fold":
            out |= targets(s[1]) | set(NAME.findall(s[3][2]))
        elif s[0] == "with":
            out |= {n for m in re.findall(r" as ([^,]+)", s[1]) for n in NAME.findall(m)}
        elif s[0] in ("def", "memo", "class"):
            out.add(s[1])
            if params and s[0] != "class":
                out |= {p if s[0] == "memo" else p[0] for p in s[2]}
        elif s[0] == "for":
            out |= set(NAME.findall(s[1]))
        elif s[0] == "foldblock":
            out |= set(NAME.findall(s[3]))
        for body in children(s):
            out |= bound(body, params)
    return out


def guarded(guard, body):
    """The body of a function whose head has guards: the guards are its
    first statements, after a docstring."""
    if not guard:
        return body
    doc = len(body) > 1 and body[0][0] == "expr" and bool(DOC.match(body[0][1]))
    return body[:doc] + guard + body[doc:]


def is_memo(s):
    """A memo statement in either form: cases, or a cached def."""
    return s[0] == "memo" or (s[0] == "def" and len(s) > 5)


def ret_name(stmts):
    """The name a `ret` line of this block declares, or None."""
    for s in stmts:
        if s[0] == "assign" and len(s) == 5 or s[0] == "assign_fold" and len(s) == 6:
            return s[-1]
    return None


def yields(stmts):
    """Whether a block has a yield line of its own, not in a nested def."""
    return any(s[0] == "yield" or any(yields(b) for b in children(s)) for s in stmts)


def children(s):
    """The blocks inside a statement, except a nested def's own body."""
    if s[0] == "for":
        return [s[3]] + ([s[4]] if s[4] else [])
    if s[0] == "while":
        return [s[2]] + ([s[3]] if s[3] else [])
    if s[0] == "if":
        return [b for _, b in s[1]] + ([s[2]] if s[2] else [])
    if s[0] == "foldblock":
        return [s[6]]
    if s[0] == "assign_fold":
        return [s[4]]
    if s[0] == "with":
        return [s[2]]
    if s[0] == "try":
        _, body, handlers, other, final = s
        return [body] + [b for _, b in handlers] + [b for b in (other, final) if b]
    return []


DOC = re.compile(r'^[rRuU]?("""|\'\'\')')  # a triple-quoted string


def docstring(text, ind):
    """A multi-line string that stands as a statement, a docstring, with its
    lines after the first moved from mu's indent to the Python one."""
    first, *rest = text.split("\n")
    margin = min(
        (len(ln) - len(ln.lstrip(" ")) for ln in rest if ln.strip()), default=0
    )
    pad = "    " * ind
    return "\n".join([first] + [pad + ln[margin:] if ln.strip() else "" for ln in rest])
