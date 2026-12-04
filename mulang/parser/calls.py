"""Calls, their arguments, and the calls with special meaning."""

from .. import helpers as _helpers
from ..lexer import Hoisted, KEYWORDS, MuError, Py
from ..names import bound, flat
from ..helpers import BUILTIN_NAMES, KEYED, OPERATOR_ARGS, SCANS, SCAN_KEYWORDS


class Calls:
    """A mixin of Parser."""

    def call(self, fn, *given):
        self.expect("(")
        args, kwargs = list(given), []
        while not self.at(")"):
            if self.peek()[1] in OPERATOR_ARGS and self.peek(1)[1] in (",", ")"):
                args.append(Py(self.next()[1]))
            elif self.at("**"):
                self.next()  # kept among the named arguments, in its place
                kwargs.append((f"**{len(kwargs)}", self.expr()))
            elif self.at("*"):
                self.next()
                args.append(Py(f"*{self.expr()}"))
            elif self.peek()[0] == "NAME" and self.at("=", 1):
                k = self.next()[1]
                self.next()
                kwargs.append((k, self.arg()))
            else:
                args.append(self.arg())
            if not self.at(")"):
                self.expect(",")
        self.expect(")")
        if given:  # no longer the one argument, so Python needs its brackets
            args = [Py(f"({a})") if a.gen else a for a in args]
        return self.special(fn, args, kwargs)

    def lambda_ahead(self):
        """Whether `x ->`, `(a, b) ->` or a bare `->` starts here."""
        if self.at("->"):
            return True
        if self.peek()[0] == "NAME":
            return self.at("->", 1)
        if not self.at("("):
            return False
        j, depth = self.cursor.i, 0
        while True:
            v = self.cursor.toks[j][1]
            depth += v == "("
            depth -= v == ")"
            j += 1
            if depth == 0 or self.cursor.toks[j][0] in ("NEWLINE", "EOF"):
                break
        return depth == 0 and self.cursor.toks[j][1] == "->"

    def body(self):
        """The body of a lambda: an expression, or a push `xs <- e`."""
        e = self.expr()
        if self.at("<-"):
            self.next()
            e = Py(f"{e}.append({self.expr()})")
        return e

    def arg(self):
        """A call argument, the value of `f = x -> e` or a dict value: the
        three places a lambda may appear."""
        if self.at("->"):
            # -> e names no argument: _ is the argument, or the tuple of them
            self.next()
            inner = f"(lambda _: {self.body()})"
            return Py(f"lambda *_a: {inner}(_a[0] if len(_a) == 1 else _a)")
        if self.peek()[0] == "NAME" and self.at("->", 1):
            name = self.next()[1]
            self.next()
            return Py(f"lambda {name}: {self.body()}")
        if self.at("("):
            if self.lambda_ahead():
                self.next()
                names = []
                while not self.at(")"):
                    names.append(self.expect_kind("NAME"))
                    if not self.at(")"):
                        self.expect(",")
                self.expect(")")
                self.expect("->")
                if not names:  # () -> e takes nothing: defaultdict(() -> [0, 0])
                    return Py(f"lambda: {self.body()}")
                names = [f"_{k}" if n == "_" else n for k, n in enumerate(names)]
                # (a, b) -> e takes a and b, or one pair it unpacks
                inner = f"(lambda {', '.join(names)}: {self.body()})"
                return Py(f"lambda *_a: {inner}(*(_a[0] if len(_a) == 1 else _a))")
        mark = len(self.context.pending)
        e = self.expr()
        if self.at("for"):
            out = Py(f"{e}{self.comprehension(mark)}")
            out.gen = True
            return out
        return e

    def key_of(self, by):
        """The `key=` for a `by=`: a lambda, a block lambda, a call
        (`cmp_to_key(...)`) or a known function name as it is; a name or an
        attribute the transpiler cannot tell a function from goes through
        `_by`, which at run time passes a function on and indexes anything
        else, so `by=values` compares by the entries of values. A name the
        file binds is the file's, a helper or builtin of the same name
        notwithstanding."""
        bound = any(str(by) in names for names in self.context.known)
        if (
            str(by).startswith("lambda")
            or getattr(by, "hidden", False)
            or str(by).endswith(")")
            or not bound
            and (by in _helpers.HELPERS or by in self.file.native or by in BUILTIN_NAMES)
        ):
            return by
        self.need(helper="_by")
        return Py(f"_by({by})")

    def fold_call(self, fn, args, kw):
        """scan(op, xs) and diff(op, xs), with type=, initial= and reverse=.
        One parse for both, so the two take the same arguments. scan is
        accumulate; diff is its inverse, the first item and then op(item,
        the item before it): `diff(-, scan(+, xs))` is xs."""
        line = self.peek()[2]
        if len(args) != 2:
            raise MuError(f"line {line}: {fn} takes an operator and an iterable: {fn}(+, xs)")
        extra = sorted(set(kw) - set(SCAN_KEYWORDS))
        if extra:
            raise MuError(
                f"line {line}: {fn} takes no {extra[0]}=; its keywords are"
                f" {', '.join(k + '=' for k in SCAN_KEYWORDS)}"
            )
        op, xs = args
        if op in OPERATOR_ARGS and not (fn == "scan" and op == "+"):  # + is accumulate's own
            self.need("import operator")
            op = f"operator.{OPERATOR_ARGS[op]}"
        # type=list or type=tuple builds the result; with no type it is an iterator
        kind = kw.get("type", "None")
        # initial=v is the first item: scan starts at v, one item longer;
        # diff gives v in place of xs[0], the same length
        start = kw.get("initial")
        if fn == "scan":
            self.need("from itertools import accumulate")
            head = "accumulate("
            tail = (f", {op}" if op != "+" else "") + (f", initial={start}" if start else "")
        else:
            self.need(helper="_diff")
            head = f"_diff({op}, "
            tail = f", initial={start}" if start else ""
        if kw.get("reverse") == "True":
            # from the right: run on the reversed list, then flip it back
            call = f"{head}{xs}[::-1]{tail})"
            if kind == "None":
                return Py(f"reversed(list({call}))")
            return Py(f"{kind}({call})[::-1]")
        call = f"{head}{xs}{tail})"
        return Py(call if kind == "None" else f"{kind}({call})")

    def special(self, fn, args, kwargs):
        kw = {k: v for k, v in kwargs}
        if fn == "dict":
            self.need(helper="Rec")
            fn = Py("Rec")
        if fn == "ceil" and len(args) == 1 and args[0].div:
            a, b = args[0].div
            return Py(f"-(-({a}) // ({b}))")
        if fn == "floor" and len(args) == 1 and args[0].div:
            a, b = args[0].div
            return Py(f"({a}) // ({b})")
        if fn in KEYED and "by" in kw:
            kw["key"] = self.key_of(kw.pop("by"))
        if fn == "sort":
            fn = "sorted"
        if fn == "filter" and "by" in kw and len(args) == 1:
            # filter(xs, by=f): the items f holds for, as a list
            return Py(f"list(filter({self.key_of(kw['by'])}, {args[0]}))")
        if fn in SCANS:
            return self.fold_call(fn, args, kw)
        if fn == "counter":
            self.need("from collections import Counter")
            fn = "Counter"
        if fn in ("ceil", "floor"):
            self.need(f"from math import {fn}")
        if fn in self.file.native:
            self.need(helper=self.file.native[fn])
        elif fn in _helpers.HELPERS and fn not in self.file.imported:
            self.need(helper=fn)
        parts = list(args) + [
            f"**{v}" if k.startswith("**") else f"{k}={v}" for k, v in kw.items()
        ]
        return Py(f"{fn}({', '.join(parts)})")

    def fold(self, allow_block=False):
        """sum|max|min|count [from e] for [target in] iter [if cond] (: body | block).
        With no `target in`, the item is `_`."""
        line = self.peek()[2]
        op = self.next()[1]
        start = None
        if self.at("from"):
            self.next()
            start = self.arith()
        self.expect("for")
        if self.names_a_target():
            tgt, wrap = self.target()
            self.expect("in")
            it = self.wrapped(self.or_(), wrap)
        else:
            tgt, it = "_", self.or_()
        where, mark = None, len(self.context.pending)
        if self.at("if"):
            self.next()
            where = self.or_()
            if self.at("?"):
                raise MuError(
                    f"line {self.peek()[2]}: no `? :` in a fold's if; bracket it"
                )
        block = (
            allow_block and self.peek()[0] == "NEWLINE" and self.peek(1)[0] == "INDENT"
        )
        self.file.folds.append((op, start is not None, where is not None, block))
        if block:
            return (op, start, tgt, it, where)
        body = None
        if self.at(":"):
            self.next()
            body = self.expr()
        self.hoisted_reads(mark, tgt, line)
        cond = f" if {where}" if where else ""
        # a list, not a generator: sum, max and min are C functions, and a
        # generator they pull from puts every level of a memo's recursion
        # through C, which Python 3.12 and 3.13 cut short whatever
        # sys.setrecursionlimit says. A comprehension runs inline.
        if op == "count":
            test = " and ".join(f"({c})" for c in (where, body) if c)
            gen = f"[1 for {tgt} in {it}" + (f" if {test}" if test else "") + "]"
            return Py(f"({start} + sum({gen}))" if start else f"sum({gen})")
        if body is None:
            raise MuError(f"line {self.peek()[2]}: {op} for needs ': value' or a block")
        gen = f"[{body} for {tgt} in {it}{cond}]"
        if op == "sum":
            return Py(f"sum({gen}, {start})" if start else f"sum({gen})")
        if start is None:
            return Py(f"{op}({gen})")
        return Py(f"{op}({start}, {op}({gen}, default={start}))")

    def fold_in_ahead(self):
        """Whether `sum f in xs` starts here: a fold word, one name, `in`."""
        t = self.peek(1)
        return t[0] == "NAME" and t[1] not in KEYWORDS and self.at("in", 2)

    def fold_in(self):
        """sum|max|min|count NAME in iter: NAME applied to each item the way
        a `by=` key is, a function called and anything else indexed, and the
        results folded. count counts the items NAME holds for. A helper or
        a builtin is called inline; a name the file binds goes through
        `_each`, which tests it once and applies it to every item."""
        op = self.next()[1]
        fn = self.next()[1]
        self.expect("in")
        it = self.or_()
        if (fn in _helpers.HELPERS and fn not in self.file.imported) or fn in self.file.native:
            self.file.bare.add(fn)
        self.file.folds.append((op, False, False, False))
        if str(self.key_of(Py(fn))) == fn:
            if op == "count":
                return Py(f"sum([1 for _ in {it} if {fn}(_)])")
            return Py(f"{op}([{fn}(_) for _ in {it}])")
        self.need(helper="_each")
        each = f"_each({fn}, {it})"
        return Py(f"sum(map(bool, {each}))" if op == "count" else f"{op}({each})")

    def first_block_ahead(self):
        """Whether `first k in lo..hi` with no `if` ends the line and a block
        follows: the block form, its last line the test."""
        if not (self.at("first") and self.peek(1)[0] == "NAME" and self.at("in", 2)):
            return False
        j, depth = self.cursor.i + 3, 0
        while self.cursor.toks[j][0] not in ("NEWLINE", "EOF"):
            kind, val = self.cursor.toks[j][:2]
            depth += val in "([{"
            depth -= val in ")]}"
            if depth == 0 and (kind, val) == ("NAME", "if"):
                return False
            j += 1
        return self.cursor.toks[j + 1][0] == "INDENT"

    def first(self, block=False):
        """first k in lo..hi if pred: the least k with pred true (pred
        monotone). With block, the test may be a block under the line, its
        last line the value, compiled to a def with a hidden name."""
        line = self.expect("first")[2]
        k = self.expect_kind("NAME")
        self.expect("in")
        rng = self.range_()
        if not rng.rng:
            raise MuError(f"line {self.peek()[2]}: first needs a range lo..hi")
        self.need("from bisect import bisect_left")
        lo = rng.rng[0]
        if block and self.peek()[0] == "NEWLINE" and self.peek(1)[0] == "INDENT":
            self.next()
            self.next()
            self.file.hoisted += 1
            name = Py(f"_first{self.file.hoisted}")
            name.hidden = True
            with self.context.scope({k}):
                body = []
                while self.peek()[0] != "DEDENT":
                    body += flat(self.stmt())
                self.next()
            if not body or body[-1][0] != "expr":
                raise MuError(f"line {line}: the last line of a first block must be the test")
            d = Hoisted(("def", name, [(Py(k), None)], None, body))
            self.file.at_line[id(d)] = line
            self.context.pending.append(d)
            return Py(f"{lo} + bisect_left({rng}, True, key={name})")
        self.expect("if")
        pred = self.expr()
        return Py(f"{lo} + bisect_left({rng}, True, key=lambda {k}: {pred})")
