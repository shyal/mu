"""The formatter: mu source, laid out the one way."""

import re

from .lexer import (
    Brackets,
    FOLDS,
    KEYWORDS,
    MuError,
    NOT_ARGS,
    STATEMENT_WORDS,
    TOKEN,
    TYPE_AFTER_Q,
    guard_colon,
    more_guard,
    opens_block,
    triple,
)


TIGHT = {"..", "..<", "."}


def gap(prev, cur, unary, subscript, paren=False):
    """The spacing written between two tokens on one line. Inside round
    brackets `=` names an argument and is tight: f(xs, by=key)."""
    (pk, pv), (ck, cv) = prev, cur
    if pk == "GIVEN":
        return ""
    if paren and "=" in (pv, cv) and "OP" in (pk, ck):
        if (pk, pv) == ("OP", "=") or (ck, cv) == ("OP", "="):
            return ""
    if ck == "PRIME":
        return ""
    if ck == "COMMENT" or ck == "POP":
        return "  " if ck == "COMMENT" else " "
    if "TERN" in (pk, ck):
        return " "
    if subscript and (pk, pv) == ("OP", ",") and cv == ":":
        return " "  # x[:, :3]
    if ck == "OP" and cv in (",", ":", ")", "]", "}", "?", "!"):
        return ""  # `!` is the guard on a parameter, `n > 0! value`
    if pk == "DECO" or pk == "OP" and pv in "([{":
        return ""
    if pk == "POP":
        return " "  # a pop inside a comprehension: `[h . for _ in xs]`
    if cv in TIGHT or pv in TIGHT or unary:
        return ""
    value = pk in ("NUM", "STR") or pk == "NAME" and pv not in NOT_ARGS | KEYWORDS
    if ck == "OP" and set(cv) == {"."} and (value or pv in ")]}"):
        return ""  # a repeat: `[]..`, `0...`
    if subscript and pk == "OP" and pv == ":":
        return ""  # a slice: a[i:j], a[::-1]
    if ck == "OP" and cv in "([":
        if pk in ("NUM", "STR") or (pk == "NAME" and pv not in STATEMENT_WORDS):
            return ""
        if pk == "OP" and pv in ")]}?":
            return ""
    return " "


def pop_dots(toks):
    """A `.` not followed by a plain name is a pop; mark it so the
    formatter keeps it apart: `stack .`, never `stack.`."""
    out = list(toks)
    for k, t in enumerate(toks):
        nxt = toks[k + 1] if k + 1 < len(toks) else None
        attribute = nxt and nxt[0] == "NAME" and nxt[1] not in STATEMENT_WORDS
        if t == ("OP", ".") and not attribute:
            out[k] = ("POP", ".")
    return out




def mark_given(toks):
    """The `:` of `:f(y)` where a value starts is marked GIVEN, so the
    formatter keeps it tight to f. The `:` of a slice and of `{:list}`, and
    the `:` after a value, stay an OP."""
    out, stack, prev = list(toks), [], None
    for k, t in enumerate(toks):
        if t[0] in ("NL", "COMMENT"):
            continue
        value = prev is not None and (
            prev[0] in ("NUM", "STR", "PRIME", "POP")
            or prev[0] == "NAME" and prev[1] not in STATEMENT_WORDS | KEYWORDS
            or prev[0] == "OP" and prev[1] in (")", "]", "}")
        )
        if t[0] == "OP" and t[1] in "([{":
            stack.append("slice" if t[1] == "[" and value else t[1])
        elif t[0] == "OP" and t[1] in ")]}" and stack:
            stack.pop()
        elif t == ("OP", ":") and prev is not None and not value:
            inner = stack[-1] if stack else ""
            j = k + 1
            named = j < len(toks) and toks[j][0] == "NAME"
            while named and toks[j + 1 : j + 2] == [("OP", ".")] and toks[j + 2 : j + 3] and toks[j + 2][0] == "NAME":
                j += 2
            named = named and toks[j + 1 : j + 2] == [("OP", "(")]
            first = inner == "slice" and prev[1] in ("[", ":", ",") or prev == ("OP", "{")
            if named and not first and prev[1] not in ("else", "try", "finally", "except"):
                out[k] = ("GIVEN", ":")
        prev = out[k]
    return out


def mark_ternaries(toks):
    """A `?` that starts an expression, and the `:` that answers it, are
    marked TERN so the formatter spaces them: `c ? a : b`. A `?` that ends a
    type, `int?`, is followed by nothing or by a bracket, a comma, `=`,
    `->` or `:`, and stays an OP."""
    out, open_at, depth = list(toks), [], 0
    for k, (kind, val) in enumerate(toks):
        if kind != "OP":
            continue
        if val in "([{":
            depth += 1
        elif val in ")]}":
            depth -= 1
        elif val == "?":
            nxt = toks[k + 1] if k + 1 < len(toks) else None
            if nxt and nxt[0] != "COMMENT" and (nxt[0] == "GIVEN" or nxt[1] not in TYPE_AFTER_Q):
                out[k] = ("TERN", "?")
                open_at.append(depth)
        elif val == ":" and open_at and open_at[-1] == depth:
            open_at.pop()
            out[k] = ("TERN", ":")
    return out


def render(toks, level=0):
    """One logical line. An NL token is a line break the author made inside
    brackets: it is kept, and the next line is indented one step for each
    earlier line that left a bracket open, `f(g(` counting once. A line
    that starts by closing brackets sits with the line that opened them."""
    out, prev, unary, stack = [], None, False, []
    opened, row = [], 0  # the row each open bracket was opened on
    loop_target = False  # between a `for` and its `in`
    if toks and toks[0] == ("OP", "@"):
        toks = [("DECO", "@")] + list(toks[1:])  # a decorator, not a matmul
    for t in pop_dots(mark_ternaries(mark_given(toks))):
        if t[0] == "NL":
            out.append("\n")
            prev, unary, row = None, False, row + 1
            continue
        if prev is None and out:  # the first token after a kept line break
            rows = set(opened)
            if t[0] == "OP" and t[1] in ")]}" and opened:
                rows.discard(opened[-1])
            out.append("  " * (level + len(rows)))
        pk, pv = prev or ("OP", "(")
        if prev is not None:
            sub = bool(stack) and stack[-1] is True
            out.append(gap(prev, t, unary, sub, bool(stack) and stack[-1] == "("))
        if t[0] == "OP" and t[1] in "([{":
            # `[` right after a value opens a subscript, where `:` is tight
            after_value = pk in ("NAME", "NUM", "STR") and pv not in STATEMENT_WORDS
            after_value = after_value or pk == "OP" and pv in ")]}"
            sub = t[1] == "[" and prev is not None and after_value
            stack.append(True if sub else t[1])
            opened.append(row)
        elif t[0] == "OP" and t[1] in ")]}" and stack:
            stack.pop()
            opened.pop()
        opens = prev is None or pk == "OP" and pv not in ")]}" or pv in STATEMENT_WORDS
        opens = opens or pk == "TERN" or (pk, pv) == ("NAME", "by")  # 0..n by -2
        unary = t[0] == "OP" and (
            t[1] in ("-", "~")
            and opens
            or t[1] in ("<", ">", "+")
            and pv == "for"  # the loop mark: for >i, x in xs, for +p in xs
            or t[1] in ("<", ">", "+")
            and pv == ","
            and loop_target  # a mark after a comma: for x, >i in xs, for x, +p in xs
            or t[1] in ("*", "**")
            and (prev is None or pv in "([{," or (pk, pv) == ("NAME", "return"))
            or t[1] == ":"
            and (pk, pv) == ("OP", "{")  # {:list} keeps the default tight
        )
        out.append(t[1])
        prev = t
        if t[:2] in (("NAME", "for"), ("OP", "for")):
            loop_target = True
        elif t[:2] in (("NAME", "in"), ("OP", "in")):
            loop_target = False
    return "".join(out)


BLOCK_WORDS = {"if", "elif", "else", "for", "while", "with", "try", "except", "finally"}


def split_inline(toks):
    """(header, body) for `if cond: stmt` and the like, so the body goes on
    its own line; (toks, []) when the line has no one-line body. The block
    colon is the first one outside brackets that no fold (`sum for x in
    xs: e`) on the line claims."""
    if not toks or toks[0][0] != "NAME" or toks[0][1] not in BLOCK_WORDS:
        return toks, []
    depth, folds = 0, 0
    for k, (kind, val) in enumerate(mark_ternaries(toks)):
        if kind == "OP" and val in "([{":
            depth += 1
        elif kind == "OP" and val in ")]}":
            depth -= 1
        elif depth == 0 and kind == "NAME" and val in FOLDS and k + 1 < len(toks):
            folds += toks[k + 1][1] in ("for", "from")
        elif depth == 0 and (kind, val) == ("OP", ":"):
            if folds:
                folds -= 1
                continue
            body = toks[k + 1 :]
            if not body or body[0][0] == "COMMENT":
                return toks, []
            return toks[:k], body
    return toks, []


def top_arrow(text):
    """Index of the first ` -> ` outside brackets, or -1."""
    depth = 0
    for i, ch in enumerate(text):
        depth += ch in "([{"
        depth -= ch in ")]}"
        if depth == 0 and text.startswith(" -> ", i):
            return i
    return -1


def guard_arrow(text):
    """Index of the `->` that a guard follows in this line of a head."""
    i = text.find("->")
    while i >= 0 and not guard_colon(text, i + 2):
        i = text.find("->", i + 2)
    return i


def align_cases(lines):
    """Pad the guards of consecutive `| guard -> value` lines to one width."""
    i = 0
    while i < len(lines):
        j = i
        while j < len(lines) and lines[j] and lines[j][1].startswith("| "):
            j += 1
        run = [k for k in range(i, j) if top_arrow(lines[k][1]) >= 0]
        if run:
            width = max(top_arrow(lines[k][1]) for k in run)
            for k in run:
                level, text = lines[k]
                a = top_arrow(text)
                lines[k] = (level, text[:a].ljust(width) + text[a:])
        i = max(j, i + 1)
    return lines


ONE_LINE_DEF = re.compile(r"def \w+\(.*\)(?: -> [^:]+)?: \S")


def set_apart(prev, level, body, in_class):
    """Whether a blank line goes above this line: a top-level def or class,
    its decorators and its comments, and a method of a class are set apart,
    except right under a block header or under a comment or decorator."""
    if prev is None:
        return False
    if ONE_LINE_DEF.match(body) and ONE_LINE_DEF.match(prev[1]) and prev[0] == level:
        return False  # one-line defs in a row stay together
    top = body.startswith(("def ", "memo ", "class ", "#", "@")) and (
        level == 0 or level == 1 and in_class
    )
    return top and not prev[1].startswith(("#", "@")) and prev[0] >= level


WIDTH = 88  # a bracketed expression joined onto one line must fit in this


def without_trailing_commas(toks):
    """A comma right before a closing bracket goes, unless it makes a
    one-element tuple, `(x,)`: a paren that is not a call's and holds no
    other comma of its own."""
    drop, stack = set(), []  # stack: [open index, commas inside, is a tuple]
    for k, (kind, val) in enumerate(toks):
        if kind != "OP":
            continue
        if val in "([{":
            prev = toks[k - 1] if k else ("OP", "(")
            call = prev[0] in ("NAME", "STR") or prev[1] in (")", "]")
            stack.append([k, 0, val == "(" and not call])
        elif val == "," and stack:
            stack[-1][1] += 1
        elif val in ")]}" and stack:
            _, commas, tuple_ = stack.pop()
            if toks[k - 1] == ("OP", ",") and not (tuple_ and commas == 1):
                drop.add(k - 1)
    return [t for k, t in enumerate(toks) if k not in drop]


def kept_breaks(toks, level):
    """The line breaks an author made inside brackets go when the line,
    joined, fits in WIDTH and holds no comment that would swallow the code
    after it. Otherwise they stay."""
    if not any(t[0] == "NL" for t in toks):
        return toks
    joined = [t for t in toks if t[0] != "NL"]
    joined = without_trailing_commas(joined)
    inside = any(t[0] == "COMMENT" for t in joined[:-1])
    if not inside and 2 * level + len(render(joined)) <= WIDTH:
        return joined
    return toks


def fmt(src):
    """Reprint a mu program: two-space blocks, one space around binary
    operators, no space in ranges, `->` aligned down a memo's cases, one
    blank line between top-level defs and classes and between the methods
    of a class, and every one-line body (`if c: x`) moved onto its own
    indented line. A bracketed expression split over several lines is
    joined into one when it fits in WIDTH and holds no comment; otherwise
    its line breaks stay, each line indented one step per open bracket.
    fmt(fmt(s)) == fmt(s)."""
    lines, indents, buf, depth, blank, level = [], [0], [], 0, False, 0
    in_class = False  # the current top-level block is a class
    stack = Brackets(indents)
    # for each open block brace, what its lines add to the count of open
    # indents to get their level: the brace may stand on a line that
    # continues a statement, and that line is joined to the one above or
    # is indented one step per open bracket
    shifts = []
    guards = also = False  # the line above has a guard in a head; this line is one more
    rows, k = src.splitlines(), -1
    while k + 1 < len(rows):
        k += 1
        n, line = k + 1, rows[k]
        if depth == 0:
            body = line.strip()
            if not body:
                blank = bool(lines)
                continue
            ind = len(line) - len(line.lstrip(" "))
            if body.startswith("#"):
                # a comment opening a block sits one level in
                level = sum(1 for d in indents[1:] if d <= ind) + (ind > indents[-1])
                level += shifts[-1] if shifts else 0
            else:
                also = guards and ind > indents[-1] and more_guard(line)
                guards = also
                if not also:
                    if ind > indents[-1]:
                        indents.append(ind)
                    while ind < indents[-1]:
                        stack.leave(n)
                    if ind != indents[-1]:
                        raise MuError(f"line {n}: {stack.mismatch(body)}")
                    level = len(indents) - 1 + (shifts[-1] if shifts else 0)
            if level == 0 and not body.startswith(("#", "@")):
                in_class = body.startswith("class ")
            if lines and not also and (blank or set_apart(lines[-1], level, body, in_class)):
                lines.append(None)
            blank = False
        pos, glue = 0, -1  # glue: where a number just ended
        opens = False  # a block brace opens on this line
        while pos < len(line):
            long = triple(rows, k, pos)
            if long:
                text, k, pos = long
                line = rows[k]
                buf.append(("STR", text))
                continue
            m = TOKEN.match(line, pos)
            if not m:
                raise MuError(f"line {n}: unexpected character {line[pos]!r}")
            pos = m.end()
            if m.lastgroup == "ws":
                continue
            val = m.group()
            if m.lastgroup == "op" and val in "([{":
                if val == "{" and opens_block(line, pos, rows, k):
                    depth, opens = stack.block(line, depth, n), True  # its lines stay
                else:
                    depth += 1
                    stack.append(val)
            elif m.lastgroup == "op" and val in ")]}":
                if stack and isinstance(stack[-1], tuple):
                    shifts.pop()
                depth = stack.close(depth, n)
            elif val == "->" and depth == 0 and not guards and not m.lastgroup == "comment":
                guards = guard_colon(line, pos)
            if m.lastgroup == "name" and buf and buf[-1][0] == "NUM" and glue == m.start():
                buf[-1] = ("NUM", buf[-1][1] + val)  # `2x` stays one token
                continue
            buf.append((m.lastgroup.upper(), val))
            glue = pos if m.lastgroup == "num" else -1
        if depth and buf and buf[-1][0] != "NL":
            buf.append(("NL", ""))  # a line break inside brackets is kept
        if depth == 0 and buf and also:
            # one more guard goes under the `->` of the head, in its entry
            at, text = lines[-1]
            last = text.rsplit("\n", 1)[-1]
            col = guard_arrow(last) + (0 if "\n" in text else 2 * at)
            lines[-1] = (at, text + "\n" + " " * col + render(kept_breaks(buf, at), at))
            buf, also = [], False
        if depth == 0 and buf:
            at = level
            while buf:  # `if c: stmt` becomes a header and an indented body
                head, buf = split_inline(buf)
                lines.append((at, render(kept_breaks(head, at), at)))
                at += 1
            if opens:  # the level of the line that holds the brace, plus one
                at, text = lines[-1]
                if "\n" in text:
                    last = text.rsplit("\n", 1)[1]
                    at = (len(last) - len(last.lstrip(" "))) // 2
                shifts.append(at + 1 - stack[-1][2])
    if depth:
        raise MuError("unclosed bracket at end of file")
    lines = align_cases(lines)
    text = ["" if ln is None else "  " * ln[0] + ln[1] for ln in lines]
    return "\n".join(text).strip("\n") + "\n"
