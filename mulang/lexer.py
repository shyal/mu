"""mu's tokens: the lexer, and the heads of blocks and guards."""

import re


VERSION = "0.24"

KEYWORDS = {"from", "in", "not", "and", "or", "if", "else", "is", "as"}
# names that stay Python's `is`, the identity test, on the right of `is`
IDENTITY = {"None", "True", "False", "none", "true", "false", "self", "cls", "mu", "inf", "Ellipsis", "NotImplemented"}
# names that end a call written without brackets
NOT_ARGS = {"from", "in", "not", "and", "or", "if", "else", "is", "for", "while"}
NOT_ARGS |= {"elif", "def", "memo", "return", "del", "assert", "pass", "break"}
NOT_ARGS |= {"continue", "import", "extends", "yield", "class"}
NOT_ARGS |= {"as", "with", "try", "except", "finally", "raise", "global", "nonlocal"}
NOT_ARGS |= {"async", "by"}
AUGMENTED = {
    "=",
    "+=",
    "-=",
    "*=",
    "/=",
    "//=",
    "%=",
    "**=",
    "&=",
    "|=",
    "^=",
    "<<=",
    ">>=",
    "@=",
}
IN_PLACE = {
    "+=": "iadd",
    "-=": "isub",
    "*=": "imul",
    "/=": "itruediv",
    "//=": "ifloordiv",
    "%=": "imod",
    "**=": "ipow",
    "|=": "ior",
    "&=": "iand",
    "^=": "ixor",
    "<<=": "ilshift",
    ">>=": "irshift",
    "@=": "imatmul",
}
FOLDS = {"sum", "max", "min", "count"}
CONSTANTS = {"true": "True", "false": "False", "none": "None"}

TOKEN = re.compile(
    r"(?P<ws>[ \t]+)"
    r"|(?P<comment>#.*)"
    r"|(?P<num>0[xX][\da-fA-F_]+|0[oO][0-7_]+|0[bB][01_]+"
    r"|\d[\d_]*(?:\.\d[\d_]*)?(?:[eE][-+]?\d+)?)"
    r"|(?P<prime>(?<=\w)')"
    r"|(?P<str>[fFrRbB]{0,2}'[^'\n]*'|[fFrRbB]{0,2}\"[^\"\n]*\")"
    r"|(?P<name>[A-Za-z_]\w*)"
    r"|(?P<op>\.{4,}|\.\.\.|\.\.<|\.\.|->|<-|//=|<<=|>>=|\*\*=|==|!=|<=|>=|\+=|-=|\*=|/=|%=|&=|\|=|\^=|@=|:="
    r"|<<|>>|//|\*\*|[-+*/%<>=()\[\]{},:|.&^~?@!])"
)


TRIPLE = re.compile(r"[fFrRbB]{0,2}('''|\"\"\")")


class MuError(Exception):
    def __init__(self, msg, eof=False):
        super().__init__(msg)
        self.eof = eof  # the input ended early: more lines may complete it


class Reprime(Exception):
    """`f'`, `r'` or `b'` met as a string while that name is bound: parse
    again with the name and a PRIME there."""

    def __init__(self, at):
        super().__init__(at)
        self.at = at  # (line, column)


def triple(lines, k, pos):
    """The triple-quoted string that starts at lines[k][pos], which may run
    over several lines: (text, k, pos) with k and pos just past its closing
    quotes. None when no triple quote starts there."""
    m = TRIPLE.match(lines[k], pos)
    if not m:
        return None
    quote, first, parts, at = m.group(1), k, [], m.end()
    while True:
        end = lines[k].find(quote, at)
        if end >= 0:
            parts.append(lines[k][pos : end + 3])
            return "\n".join(parts), k, end + 3
        parts.append(lines[k][pos:])
        k, pos, at = k + 1, 0, 0
        if k == len(lines):
            raise MuError(f"line {first + 1}: unclosed {quote} string", eof=True)


PREFIXED = re.compile(r"[fFrRbB]{1,2}'(?!'')")
# what a prime-marked name compiles to before the line that binds it again
# takes the mark off: `min_price'` is __mu_prime__min_price until then
PRIMED = "__mu_prime__"
# the head of a block lambda: its parameters and `->`
HEAD = r"(?:->|[A-Za-z_]\w*\s*->|\((?:\s*[A-Za-z_]\w*\s*,)*\s*(?:[A-Za-z_]\w*\s*)?\)\s*->)"
BLOCK_HEAD = re.compile(rf"\s*{HEAD}\s*(?:#.*)?$")  # `{p ->` ends the line
HEAD_LINE = re.compile(rf"^\s*{HEAD}\s*(?:#.*)?$")  # a line that is a head
BLANK = re.compile(r"\s*(?:#.*)?$")  # nothing, or a comment
HEAD_START = re.compile(rf"\s*{HEAD}")  # a head, and more on its line


def bang_head(line, pos):
    """Where the head of a block lambda ends, just past its `->`, when a
    parameter of the head has a guard: `(c! v, p) ->` or `c! v ->`. None
    for any other text."""
    depth, bang = 0, False
    at = 1 if line[pos:].lstrip().startswith("(") else 0  # the depth of the parameters
    while pos < len(line):
        m = TOKEN.match(line, pos)
        if not m or m.lastgroup == "comment":
            return None
        pos, val = m.end(), m.group()
        if m.lastgroup != "op":
            continue
        if val in ("(", "[", "{"):
            depth += 1
        elif val in (")", "]", "}"):
            depth -= 1
            if depth < 0:
                return None
        elif val == "!" and depth == at:
            bang = True
        elif val == "->" and depth == 0:
            return pos if bang else None
    return None


def bang_line(line, pos):
    """Whether line[pos:] is a head with a guard on a parameter, and
    nothing after its `->`."""
    end = bang_head(line, pos)
    return end is not None and bool(BLANK.match(line, end))


def opens_block(line, pos, lines, k):
    """Whether the `{` just read at line[pos - 1] opens a block: the lambda
    head ends its line, `{p ->` or `{p -> guard: value`, or the `{` ends
    the line and the next line of code is the head."""
    if BLOCK_HEAD.match(line, pos) or bang_line(line, pos) or guard_head(lines, k, pos):
        return True
    if not BLANK.match(line, pos):
        return False
    for j in range(k + 1, len(lines)):
        nxt = lines[j]
        if nxt.strip() and not nxt.lstrip().startswith("#"):
            return bool(HEAD_LINE.match(nxt)) or bang_line(nxt, 0) or guard_head(lines, j, 0)
    return False


def deeper_next(lines, k):
    """Whether the next line of code after line k is indented more than
    line k is: line k is the head of a block."""
    ind = len(lines[k]) - len(lines[k].lstrip(" "))
    for nxt in lines[k + 1 :]:
        if nxt.strip() and not nxt.lstrip().startswith("#"):
            return len(nxt) - len(nxt.lstrip(" ")) > ind
    return False


def guard_colon(line, pos):
    """Whether line[pos:] has the `:` of a head guard, `guard: value`: a
    `:` outside brackets that answers no `?`, with every bracket of the
    line closed."""
    depth, asks, found = 0, 0, False
    while pos < len(line):
        m = TOKEN.match(line, pos)
        if not m or m.lastgroup == "comment":
            break
        pos = m.end()
        val = m.group()
        if m.lastgroup != "op":
            continue
        if val in "([{":
            depth += 1
        elif val in ")]}":
            depth -= 1
            if depth < 0:
                return False
        elif depth == 0 and val == "?":
            asks += 1
        elif depth == 0 and val == ":":
            found, asks = found or not asks, max(asks - 1, 0)
    return found and depth == 0


def guard_head(lines, k, pos):
    """Whether lines[k][pos:] is the head of a block lambda with a guard,
    `p -> guard: value`, and the body is under it."""
    m = HEAD_START.match(lines[k], pos)
    end = m.end() if m else bang_head(lines[k], pos)
    return end is not None and guard_colon(lines[k], end) and deeper_next(lines, k)


ALSO = re.compile(r"\s*->")  # a line that starts with `->`


def more_guard(line):
    """Whether this line is one more guard of the head above it, `-> guard:
    value`. The line above has a guard in a head, and this line stands
    right of the start of that line."""
    m = ALSO.match(line)
    return bool(m) and guard_colon(line, m.end())


class Brackets(list):
    """The open brackets of a program, innermost last, over the indents of
    its open blocks. A bracket is its character. A brace that opens a block
    is (depth, floor, keep, n): the count of brackets open around it, the
    count of indents open before it, that count with the indent of its own
    line, and the number of that line. Under that brace lines are marked by indentation again, so
    the count of brackets restarts at 0 there and comes back at its `}`.
    The `}` stands at the indent of the line that holds the `{`, whether
    that line starts a statement or continues one inside brackets."""

    def __init__(self, indents):
        super().__init__()
        self.indents = indents

    def block(self, line, depth, n):
        """Open a block at a `{` on this line, line n; the depth under
        it, 0."""
        floor = len(self.indents)
        ind = len(line) - len(line.lstrip(" "))
        if ind != self.indents[-1]:
            self.indents.append(ind)  # the line continues a statement
        self.append((depth, floor, len(self.indents), n))
        return 0

    def leave(self, n):
        """Close the innermost indent, for line n, which stands left of
        it. No line stands left of the brace of the block it is in."""
        if self and len(self.indents) <= self[-1][2]:
            raise MuError(f"line {n}: this line of a block starts left of line {self[-1][3]}, which opens the block")
        self.indents.pop()

    def mismatch(self, body):
        """The message for a line, body, at an indent no open block has."""
        if self and body.startswith("}"):
            return close_at(self[-1][3])
        return "indentation does not match any block"

    def close(self, depth, n):
        """Close the innermost bracket; the depth after it."""
        top = self.pop() if self else ""
        if not isinstance(top, tuple):
            return depth - 1
        outer, floor, keep, opened = top
        if len(self.indents) != keep:
            raise MuError(f"line {n}: {close_at(opened)}")
        del self.indents[floor:]
        return outer


def close_at(n):
    """The message for a `}` that is not under the start of line n, the
    line that opens its block."""
    return f"put this }} on a line of its own, under the first character of line {n}, which opens the block"


class Col(str):
    """A token's text that remembers the column it starts at."""

    col = 0


def tokenize(src, primes=frozenset()):
    """Tokens are (kind, value, line). Blocks are marked by INDENT and DEDENT.
    A `'` directly after a letter, a digit or `_` is a PRIME token,
    `min_price'`. `f'`, `r'` and `b'` start a string, unless (line, column)
    of the name is in primes: the parser asks for that when the name is
    bound. Inside brackets lines run on, except after a `{` that ends its
    line as a lambda head, `{p ->`: that brace opens a block, and the lines
    under it are marked like any other, whatever brackets are open around
    the brace. The brackets go back to running lines on at its `}`. A line
    `-> guard: value` under a head with a guard is one more guard of that
    head: the head runs on, and the `->` of the line is an ALSO token."""
    toks, indents, depth = [], [0], 0
    guards = False  # the line above has a guard in a head
    stack = Brackets(indents)
    lines, k = src.splitlines(), -1
    while k + 1 < len(lines):
        k += 1
        n, line = k + 1, lines[k]
        if depth == 0:
            body = line.strip()
            if not body or body.startswith("#"):
                continue
            ind = len(line) - len(line.lstrip(" "))
            also = guards and ind > indents[-1] and more_guard(line)
            guards = False
            if also:
                toks.pop()  # the NEWLINE of the line above: the head runs on
                start = line.index("->")
                val = Col("\n->")
                val.col = start
                toks.append(("ALSO", val, n))
                line = " " * (start + 2) + line[start + 2 :]
                guards = True
            else:
                if ind > indents[-1]:
                    indents.append(ind)
                    toks.append(("INDENT", "", n))
                while ind < indents[-1]:
                    stack.leave(n)
                    toks.append(("DEDENT", "", n))
                if ind != indents[-1]:
                    raise MuError(f"line {n}: {stack.mismatch(body)}")
        pos = 0
        while pos < len(line):
            long = triple(lines, k, pos)
            if long:
                text, k, pos = long
                line = lines[k]
                toks.append(("STR", text, n))
                continue
            if (n, pos) in primes:
                m = NAME.match(line, pos)
            else:
                m = TOKEN.match(line, pos)
            if not m:
                raise MuError(f"line {n}: unexpected character {line[pos]!r}")
            start, pos = pos, m.end()
            kind = m.lastgroup or "name"
            if kind in ("ws", "comment"):
                continue
            val = Col(m.group())
            val.col = start
            if val == "!" and (line[start - 1 : start].isspace() or line[pos : pos + 1] != " "):
                raise MuError(
                    f"line {n}: write a guard on a parameter as `condition! value`:"
                    " no space before the `!`, one space after it"
                )
            if val in "([{":
                if val == "{" and opens_block(line, pos, lines, k):
                    depth = stack.block(line, depth, n)
                else:
                    depth += 1
                    stack.append(val)
            elif val in ")]}":
                depth = stack.close(depth, n)
            elif val == "->" and depth == 0 and not guards:
                guards = guard_colon(line, pos)
            toks.append((kind.upper(), val, n))
        if depth == 0 and toks and toks[-1][0] not in ("NEWLINE", "INDENT", "DEDENT"):
            toks.append(("NEWLINE", "", n))
    end = toks[-1][2] if toks else 1  # the end of the file is on its last line
    toks += [("DEDENT", "", end)] * (len(indents) - 1) + [("EOF", "", end)]
    return toks


class Py(str):
    """Python source for one expression, with facts the parser needs later."""

    div = None  # (a, b) when the expression is exactly a / b
    rng = None  # (lo, hi_exclusive) when the expression is a range
    parts = None  # the member types when a type is a parenthesized tuple
    gen = False  # a generator argument, `y for y in ys`, unbracketed
    call = False  # a call that dropped its brackets, `f x`
    pair = False  # a `k: v` or `**d` item of a dict
    repeats = None  # [(item, copies)] when a right side of = repeats, `[]..`
    is_async = False  # the name of an `async def`
    convert = None  # the line after `int(a), b = ...` that converts a
    orparts = None  # (x, d) when the expression is exactly x or d
    filling = None  # (head, dict, tail) when the expression is exactly {:f: k op v for ...}
    cmpparts: "tuple[str, str, str] | None" = (
        None  # (a, op, b) when the expression is exactly a op b
    )
    cond = False  # a conditional expression, `a if c else b`, unbracketed
    default = None  # a parameter's default value, `by=x -> x`
    star = ""  # a parameter's `*` or `**`: `*args`, `**kwargs`


class TargetError(MuError):
    """A `>` or `<` in the wrong place in a loop target. `names_a_target`
    lets it through, so the misuse is reported instead of read as `for xs`."""


class Hoisted(tuple):
    """A def the parser writes for a block lambda or a first block. It is
    placed before the statement that holds the expression. reads: the
    names its body reads from outside itself."""

    reads = frozenset()


class Decorated(tuple):
    """A def or memo statement with `@` lines above it."""

    decorators = ()  # (mu line, Python expression) for each `@` line

NAME = re.compile(r"[A-Za-z_]\w*")

TYPE_AFTER_Q = {",", ")", "]", "}", "=", "->", ":"}

STATEMENT_WORDS = {
    "def", "memo", "for", "in", "is", "if", "elif", "else", "while", "return", "and",
    "or", "not", "from", "first", "break", "continue", "yield", "class", "extends",
    "with", "as", "try", "except", "finally", "raise", "global", "nonlocal",
    "async", "await",
}  # fmt: skip
