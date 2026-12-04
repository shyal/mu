"""Statements: the file, blocks, and each kind of statement."""

import re

from ..lexer import AUGMENTED, Decorated, FOLDS, Hoisted, MuError, NAME, PRIMED, Py
from ..names import (
    CONVERT,
    bound,
    bound_fill,
    computed,
    converted,
    filled,
    flat,
    free_names,
    imported,
    one_target,
    rebound,
    targets,
)
from ..helpers import global_names, native_import


class Statements:
    """A mixin of Parser."""

    # statements

    def program(self):
        """imports, top-level assignments (constants, a Flag class), then
        the classes and defs of the file, in order, then a script: any
        statements, run after them. A def inside a class is a method; a
        top-level def is a plain function."""
        tops, self.file.globals, self.file.script = [], [], []
        self.file.script_line = None  # where the script starts
        self.file.docstring = None  # a string the file opens with, its __doc__
        if self.peek()[0] == "STR" and self.peek(1)[0] == "NEWLINE":
            self.file.docstring = self.next()[1]
            self.next()
        while self.peek()[0] != "EOF":
            t = self.peek()
            if self.file.script_line is None and (self.at("import") or self.at("from")):
                line = self.import_line()
                if line is not None:
                    self.file.imports.add(line)
            elif self.file.script_line is None and self.top_ahead():
                tops.append(self.stmt())
            else:
                for s in flat(self.stmt()):
                    # an assignment after a script line stays in the script,
                    # where it runs in its turn
                    lead = not tops and self.file.script_line is None
                    if lead and s[0] in ("assign", "annassign"):
                        self.file.globals.append(s)
                    else:
                        if self.file.script_line is None:
                            self.file.script_line = t[2]
                        self.file.script.append(s)
        return tops

    def top_ahead(self):
        """Whether a class or a def starts here, under any `@` lines."""
        j = self.cursor.i
        while self.cursor.toks[j][:2] == ("OP", "@"):
            while self.cursor.toks[j][0] not in ("NEWLINE", "EOF"):
                j += 1
            j += self.cursor.toks[j][0] == "NEWLINE"
        j += self.cursor.toks[j][:2] == ("NAME", "async")
        return self.cursor.toks[j][:2] in (("NAME", "def"), ("NAME", "class"))

    def import_line(self):
        """`import a.b` or `from a.b import c, d`, passed through to Python;
        None for an import from a mu module, whose defs are pasted."""
        at = self.peek()[2]
        words = []
        while self.peek()[0] != "NEWLINE":
            words.append(self.next()[1])
        self.next()
        if words[0] == "from":
            if "import" not in words or words[-1] == "import":
                raise MuError(f"line {at}: expected from module import names")
            k = words.index("import")
            names = " ".join(words[k + 1 :]).replace(" ,", ",")
            line = f"from {''.join(words[1:k])} import {names}"
        else:
            line = "import " + re.sub(r" ?\. ?", ".", " ".join(words[1:])).replace(" ,", ",")
        self.context.known[0] |= imported(line)
        names = native_import(line, at)
        if names is None:
            self.file.imported |= imported(line)  # bound by Python: never a helper
            return line
        self.file.native.update(names)
        return None

    def statements(self):
        """Any statements, for the REPL."""
        out = []
        while self.peek()[0] != "EOF":
            out += flat(self.stmt())
        return out

    def block(self):
        """An indented block, or one statement after ':' on the same line."""
        with self.context.assignment(None):  # no `:f(y)` from outside the block
            return self.block_body()

    def block_body(self):
        if self.at(":"):
            self.next()
            return flat(self.placed(self.simple(), len(self.context.pending)))
        self.expect_kind("NEWLINE")
        self.expect_kind("INDENT")
        body = []
        while self.peek()[0] != "DEDENT":
            body += flat(self.stmt())
        self.next()
        return body

    def stmt(self):
        decorators = self.decorators()
        line = self.peek()[2]
        mark = len(self.context.pending)
        node = self.stmt_at()
        if decorators:
            node = Decorated(node)
            node.decorators = decorators
        node = self.placed(node, mark)
        for s in flat(node):
            self.file.at_line.setdefault(id(s), line)
        return node

    def placed(self, node, mark):
        """node with the defs hoisted while it was parsed (from mark on)
        placed before it: a block lambda is built where its statement runs."""
        hoisted = self.context.pending[mark:]
        del self.context.pending[mark:]
        return ("stages", hoisted + flat(node)) if hoisted else node

    def hoisted_reads(self, mark, tgt, line):
        """A block lambda inside a comprehension is built before the
        statement, where the comprehension's variable is out of reach:
        refuse one whose body reads it."""
        names = set(NAME.findall(tgt))
        for d in self.context.pending[mark:]:
            for name in sorted(d.reads & names):
                raise MuError(
                    f"line {line}: the mu block reads {name} from the loop"
                    f" around it; take {name} as a parameter"
                )

    def decorators(self):
        """The `@f` lines above a def or a memo: (line, expression) for each.
        The expression passes through to Python."""
        out = []
        while self.at("@"):
            line = self.next()[2]
            out.append((line, self.expr()))
            self.expect_kind("NEWLINE")
        defs = self.at("def") or self.at("async") and self.at("def", 1)
        if out and not (defs or self.at("memo") or self.at("class")):
            t = self.peek()
            raise MuError(
                f"line {out[-1][0]}: a decorator goes above a def, a memo or a class",
                t[0] == "EOF",
            )
        return out

    def stmt_at(self):
        t = self.peek()
        if self.at("import") or self.at("from"):
            return ("import", self.import_line())
        if self.at("def"):
            return self.def_stmt()
        if self.at("async") and self.at("def", 1):
            # `async def f()`: Python's coroutine, its body may `await`
            self.next()
            s = self.def_stmt()
            s[1].is_async = True
            return s
        if self.at("class"):
            return self.class_stmt()
        if self.at("extends"):
            raise MuError(
                f"line {t[2]}: extends goes on the class line: class Solution extends Base"
            )
        if self.at("memo") and self.peek(1)[0] == "NAME":
            return self.memo_stmt()
        if self.at("for"):
            self.next()
            it = self.repeat()
            if it is None:
                tgt, wrap = self.target()
                self.expect("in")
                it = self.wrapped(self.expr(), wrap)
            else:
                tgt = "_"
            self.context.known[-1] |= set(NAME.findall(tgt))
            return ("for", tgt, it, self.block(), self.loop_else())
        if self.at("while"):
            self.next()
            return ("while", self.expr(), self.block(), self.loop_else())
        if self.at("with"):
            return self.with_stmt()
        if self.at("try"):
            return self.try_stmt()
        if self.at("if"):
            arms = []
            self.next()
            arms.append((self.expr(), self.block()))
            while self.at("elif"):
                line = self.next()[2]
                arms.append((self.expr(), self.headed(self.block(), line)))
            return ("if", arms, self.loop_else())
        if (
            t[1] in FOLDS
            and t[0] == "NAME"
            and (self.at("for", 1) or self.at("from", 1))
        ):
            head = self.fold(allow_block=True)
            if isinstance(head, tuple):
                self.context.known[-1] |= set(NAME.findall(head[2]))
                return ("foldblock", *head, self.lifted(self.block(), head[2]))
            self.expect_kind("NEWLINE")
            return ("expr", head)
        if self.first_block_ahead():
            return ("expr", self.first(block=True))
        if (
            self.at("ret")
            and self.peek(1)[0] == "NAME"
            and (self.at("=", 2) or self.at(",", 2))
        ):
            # `ret res = [first]`, `ret res, k = [], 0`: res is the def's
            # return value
            self.next()
            name = self.peek()[1]
            s = self.simple(newline=True)
            if s[0] not in ("assign", "assign_fold"):
                raise MuError(f"line {t[2]}: a ret line takes one plain assignment")
            return (s[0], *s[1:], name)
        return self.simple(newline=True)

    def with_stmt(self):
        """`with a() as x, b()`, then its block: Python's with, no colon."""
        self.expect("with")
        items = []
        while True:
            e = self.expr()
            if self.at("as"):
                self.next()
                tgt = self.pattern()
                self.context.known[-1] |= set(NAME.findall(tgt))
                e = Py(f"{e} as {tgt}")
            items.append(e)
            if not self.at(","):
                break
            self.next()
        return ("with", ", ".join(items), self.block())

    def try_stmt(self):
        """`try`, its block, then `except [E [as e]]` blocks, an `else` and a
        `finally`, each a header on its own line, as in Python."""
        self.expect("try")
        body, handlers = self.block(), []
        while self.at("except"):
            line = self.next()[2]
            head = ""
            if not self.at(":") and self.peek()[0] != "NEWLINE":
                head = self.expr()
                if self.at("as"):
                    self.next()
                    name = self.expect_kind("NAME")
                    self.context.known[-1].add(name)
                    head = f"{head} as {name}"
            handlers.append((head, self.headed(self.block(), line)))
        other = self.loop_else()
        final = None
        if self.at("finally"):
            line = self.next()[2]
            final = self.headed(self.block(), line)
        if not handlers and final is None:
            t = self.peek()
            raise MuError(f"line {t[2]}: a try needs an except or a finally")
        return ("try", body, handlers, other, final)

    def loop_else(self):
        """The block of an `else`: a loop's, run when the loop ends without
        break, or an if's."""
        if self.at("else"):
            line = self.next()[2]
            return self.headed(self.block(), line)
        return None

    def headed(self, body, line):
        """A block whose header (`elif`, `else`) sits on its own mu line:
        the emitter maps the header to that line, not to the statement before."""
        self.file.at_line[id(body)] = line
        return body

    def simple(self, newline=False):
        if self.at("return"):
            self.next()
            val = None if self.peek()[0] == "NEWLINE" else self.exprlist()
            s = ("return", val)
        elif self.at("break") or self.at("continue") or self.at("pass"):
            s = (self.next()[1],)
        elif self.at("yield"):
            self.next()
            if self.at("from"):
                self.next()
                s = ("yield", f"from {self.expr()}")
            else:
                s = ("yield", None if self.peek()[0] == "NEWLINE" else self.exprlist())
        elif self.at("del"):
            self.next()
            s = ("del", self.exprlist())
        elif self.at("assert"):
            self.next()
            s = ("assert", self.exprlist())
        elif self.at("raise"):
            self.next()
            val = None if self.peek()[0] == "NEWLINE" else self.expr()
            if val is not None and self.at("from"):
                self.next()
                val = Py(f"{val} from {self.expr()}")
            s = ("raise", val)
        elif self.at("global") or self.at("nonlocal"):
            kind = self.next()[1]
            names = [self.expect_kind("NAME")]
            while self.at(","):
                self.next()
                names.append(self.expect_kind("NAME"))
            self.context.known[-1] |= set(names)
            s = (kind, ", ".join(names))
        else:
            line = self.peek()[2]
            lhs = self.exprlist()
            if self.at("<-"):
                # push: `stack <- x` appends x
                self.next()
                s = ("push", f"{lhs}.append({self.expr()})")
            elif self.at(":"):
                # `n_layer: int = 12`: a typed assignment, or a field `x: T`
                self.next()
                t = self.type()
                val = None
                if self.at("="):
                    self.next()
                    val = self.arg() if self.lambda_ahead() else self.exprlist()
                    val = bound_fill(lhs, val)  # `D: dict = {:int: ... D ...}`
                self.context.known[-1] |= targets(lhs)
                s = ("annassign", lhs, t, val)
            elif self.peek()[1] in AUGMENTED and self.peek()[0] == "OP":
                op = self.next()[1]
                if op == "=" and self.fold_block_ahead():
                    # `res = count for x in xs` then a block: the fold's value
                    head = self.fold(allow_block=True)
                    self.context.known[-1] |= set(NAME.findall(head[2])) | targets(lhs)
                    body = self.lifted(self.block(), head[2])
                    return ("assign_fold", lhs, op, head, body)
                rhs = self.right_side(lhs, op, line)
                reads = self.context.reads
                sides = [lhs]
                while op == "=" and self.at("="):
                    # chained: `a = b = 0` keeps every target in lhs
                    self.next()
                    sides.append(rhs)
                    if rhs.repeats:
                        raise MuError(f"line {line}: a repeat `x..` cannot be in a chained `=`")
                    lhs, rhs = Py(f"{lhs} = {rhs}"), self.exprlist(repeat=True)
                    rhs = bound_fill(sides[-1], rhs)
                    if rhs.repeats:
                        raise MuError(f"line {line}: a repeat `x..` cannot be in a chained `=`")
                if op == "=" and len(sides) == 1:
                    rhs = filled(lhs, rhs, line)
                # `int(a) = x` alone converts a, as `int(a), b = x` does
                alone = op == "=" and len(sides) == 1 and CONVERT.fullmatch(lhs)
                if op == "=" and not alone and any(computed(x) for x in sides):
                    s = self.stages(sides, rhs, line, reads)
                else:
                    if op == "=":
                        lhs = converted(lhs)
                        self.context.known[-1] |= targets(lhs)
                    s = ("assign", lhs, op, rhs)
                    if alone:
                        # and a is the line's value, when the block ends here
                        s = ("stages", [s, ("tail", lhs)])
            else:
                s = ("expr", lhs)
        if newline or self.peek()[0] == "NEWLINE":
            self.expect_kind("NEWLINE")
        return s

    def right_side(self, lhs, op, line):
        """The right of `lhs op`. After one target and a plain `=`, `:f(y)`
        in it is `f(lhs, y)`. When the right side is a default dict fill
        that reads the name it is assigned to, the name is the dict that
        the fill builds: `D = {:int: a = D[a - 1] + 1 for a in xs}`."""
        given = lhs if op == "=" and one_target(lhs) else None
        with self.context.assignment(given):
            if op == "=" and self.lambda_ahead():
                rhs = self.arg()
            else:
                rhs = self.exprlist(repeat=op == "=")
            self.context.reads = set()
            if self.context.gave:
                # in a chain the sides on the right are value sides, bound
                # first; stages checks that none of them binds what this reads
                self.context.reads = targets(lhs) | set(NAME.findall(lhs))
                if ".pop()" in lhs or ":=" in lhs:
                    raise MuError(
                        f"line {line}: `{lhs}` is read and then assigned by `:f(y)`;"
                        " it cannot pop or bind"
                    )
                again = targets(lhs) | set(NAME.findall(lhs))
                again &= rebound(rhs)
                if again:
                    raise MuError(
                        f"line {line}: `:f(y)` reads {min(again)} of `{lhs}`, and the"
                        f" right side binds {min(again)} again; use another name there"
                    )
            return bound_fill(lhs, rhs) if op == "=" else rhs

    def given_ahead(self, k=0):
        """Whether `:f(` or `:a.f(` starts at the k-th token from here."""
        if not (self.at(":", k) and self.peek(k + 1)[0] == "NAME"):
            return False
        k += 2
        while self.at(".", k) and self.peek(k + 1)[0] == "NAME":
            k += 2
        return self.at("(", k)

    def given_call(self):
        """`:f(y)` on the right of `x = `: f(x, y)."""
        line = self.next()[2]
        if self.context.given is None:
            raise MuError(
                f"line {line}: `:f(y)` is f(x, y) on the right of `x = `,"
                " with one target; here there is none"
            )
        self.context.gave = True
        fn = self.primary()
        while self.at("."):
            self.next()
            fn = Py(f"{fn}.{self.next()[1]}")
        return self.call(fn, Py(self.context.given))

    def fold_block_ahead(self):
        """Whether a fold with a block starts here: `sum for ...` or `sum
        from ...` with no `:` on the line, and a block under it."""
        t = self.peek()
        if not (t[0] == "NAME" and t[1] in FOLDS and (self.at("for", 1) or self.at("from", 1))):
            return False
        j, depth = self.cursor.i + 1, 0
        while self.cursor.toks[j][0] not in ("NEWLINE", "EOF"):
            val = self.cursor.toks[j][1]
            depth += val in "([{"
            depth -= val in ")]}"
            if depth == 0 and val == ":":
                return False
            j += 1
        return self.cursor.toks[j + 1][0] == "INDENT"

    def lifted(self, body, tgt):
        """body, less the block lambdas in it that read nothing the fold's
        block binds: those go to pending, to be built once before the fold.
        One that reads a name the block sets per item stays, built per item."""
        held = bound(body) | set(NAME.findall(tgt))
        kept = []
        for s in body:
            if isinstance(s, Hoisted) and not (s.reads - {s[1]}) & held:
                self.context.pending.append(s)
            else:
                kept.append(s)
        return kept

    def stages(self, sides, rhs, line, reads=frozenset()):
        """`a * b = pair`: a side of `=` that is a value, not a target. Each
        such side binds its new names from the value on its right, one name
        to the whole value and several by unpacking, then is that value for
        the side on its left. The names are bound right to left. reads are
        the names that a `:f(y)` after the first side reads; no side to the
        right of the first binds them."""
        seen = global_names().union(*self.context.known)
        out, waiting, val = [], [], rhs

        def unread(names, at):
            hit = reads & set(names)
            if at > 0 and hit:
                raise MuError(
                    f"line {line}: `:f(y)` reads {min(hit)} of `{sides[0]}`, and a"
                    f" side on its right binds {min(hit)} first; use another name there"
                )

        for at, side in reversed(list(enumerate(sides))):
            marked = re.findall(PRIMED + r"(\w+)", side)
            side = Py(side.replace(PRIMED, ""))
            if not computed(side, seen):
                if marked:
                    raise MuError(
                        f"line {line}: `{marked[0]}'` is a target; a prime marks"
                        " a name bound again on a value side of `=`"
                    )
                unread(targets(side), at)
                waiting.insert(0, side)
                continue
            for name in marked:
                if name not in set().union(*self.context.known):
                    raise MuError(
                        f"line {line}: `{name}'` marks a name bound again,"
                        f" but {name} is not bound yet"
                    )
            # a target on its right binds its names: `a * b = a, b = pair`
            given = targets(" = ".join(waiting))
            names = [
                n for n in free_names(side)
                if (n not in seen and n not in given) or n in marked
            ]
            unread(names, at)
            if not names and not given.intersection(free_names(side)):
                read = ", ".join(free_names(side))
                why = f"{read} already defined" if read else "it names nothing"
                raise MuError(f"line {line}: `{side}` binds no new name: {why}")
            lhs = " = ".join(waiting + [", ".join(names)] * bool(names))
            out.append(("assign", Py(lhs), "=", val))
            self.context.known[-1] |= targets(" = ".join(waiting))
            waiting, val = [], side
        if waiting:
            self.context.known[-1] |= targets(" = ".join(waiting))
            out.append(("assign", Py(" = ".join(waiting)), "=", val))
        else:
            out.append(("expr", val))
        return ("stages", out)
