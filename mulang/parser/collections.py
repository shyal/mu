"""Block lambdas, list, set and dict literals, and comprehensions."""

from ..lexer import Hoisted, IN_PLACE, MuError, Py
from ..names import flat, guarded, reads_of


class Collections:
    """A mixin of Parser."""

    def block_lambda_ahead(self):
        """Whether `{` starts a block lambda: `{->`, `{x ->` or `{(a, b) ->`,
        the head on this line or on the line under the `{`."""
        j = self.cursor.i + 1
        if self.cursor.toks[j][0] == "NEWLINE" and self.cursor.toks[j + 1][0] == "INDENT":
            j += 2
        if self.cursor.toks[j][1] == "->":
            return True
        if self.cursor.toks[j][0] == "NAME" and self.cursor.toks[j + 1][1] == "->":
            return True
        if self.cursor.toks[j][1] != "(":
            return self.bang_ahead(j - self.cursor.i)
        k = j + 1
        while self.cursor.toks[k][0] == "NAME" or self.cursor.toks[k][1] == ",":
            k += 1
        if self.cursor.toks[k][1] == ")" and self.cursor.toks[k + 1][1] == "->":
            return True
        # `(n > 0! 1, t) ->`: a guard on a parameter
        depth, bang = 0, False
        while True:
            kind, val = self.cursor.toks[j][:2]
            if kind != "OP":
                if kind in ("NEWLINE", "INDENT", "DEDENT", "ALSO", "EOF"):
                    return False
            elif val in ("(", "[", "{"):
                depth += 1
            elif val in (")", "]", "}"):
                depth -= 1
                if depth == 0:
                    return bang and self.cursor.toks[j + 1][1] == "->"
            elif val == "!" and depth == 1:
                bang = True
            j += 1

    def block_lambda(self, memo=False):
        with self.context.assignment(None):  # no `:f(y)` from outside the lambda
            return self.block_lambda_body(memo)

    def block_lambda_body(self, memo=False):
        """`{p -> body}`: a function with no name of its own. The body is
        an expression on the line, or a block under the `->` closed by a
        `}` at the indent of the line that opened it; its last line is the
        value. Inside, `mu` is the function. It compiles to a def with a
        hidden name, placed before the statement that holds it, so a block
        in a one-line fold is built once and one in a fold's block once per
        item, where its names are bound. With memo, `memo {n ->`, the def is
        cached, as a `memo` statement is, and runs on the deep stack."""
        line = self.expect("{")[2]
        if memo:
            self.file.memo_used = True
            self.need(helper="cache")
            self.need("import sys")
            self.need(helper="deep")
        deep = self.peek()[0] == "NEWLINE"  # the head on its own line
        if deep:
            self.next()
            self.expect_kind("INDENT")
        names, bangs = [], []
        self.file.hoisted += 1
        name = Py(f"_mu{self.file.hoisted}")
        name.hidden = True
        with self.context.block_lambda(name):

            def one():
                if self.bang_ahead():  # `n > 0! value`: a guard on the parameter
                    p, bang = self.param_guard(names)
                    names.append(p)
                    bangs.append(bang)
                else:
                    names.append(self.expect_kind("NAME"))

            if self.at("("):
                self.next()
                while not self.at(")"):
                    one()
                    if not self.at(")"):
                        self.expect(",")
                self.expect(")")
            elif not self.at("->"):
                one()
            self.expect("->")
            with self.context.scope(names):
                guard = None
                if self.peek()[0] != "NEWLINE" and self.guard_ahead():
                    guard = self.guard()
                if self.peek()[0] == "NEWLINE":
                    self.next()
                    self.expect_kind("INDENT")
                    body = []
                    if self.at("|"):  # a case list, as a memo's
                        body = self.cases_body(self.cases())
                        if self.peek()[0] != "DEDENT":
                            t = self.peek()
                            raise MuError(
                                f"line {t[2]}: a case list is the whole body of the block"
                            )
                    while self.peek()[0] != "DEDENT":
                        body += flat(self.stmt())
                    self.next()
                    body = guarded(bangs + (guard or []), body)
                else:
                    body = guarded(bangs, [("expr", self.body())])
                if deep:
                    self.expect_kind("DEDENT")
        self.expect("}")
        d = ("def", name, [(Py(n), None) for n in names], None, body)
        d = Hoisted(d + (("memo",) if memo else ()))
        d.reads = reads_of(d)
        self.file.at_line[id(d)] = line
        self.context.pending.append(d)
        return Py(name)

    def collection(self, open_, close):
        self.expect(open_)
        if self.at(close):
            self.next()
            return self.rec("") if open_ == "{" else Py(open_ + close)
        if open_ == "{" and self.at(":"):  # {:list} is defaultdict(list)
            self.next()
            default = self.arg()
            self.need("from collections import defaultdict")
            if self.at(close):
                self.next()
                return Py(f"defaultdict({default})")
            return self.collected(default, close)
        mark = len(self.context.pending)
        first = self.pushed(self.item(open_))
        if self.at("for"):
            gen = self.comprehension(mark)
            self.expect(close)
            out = Py(f"{open_}{first}{gen}{close}")
            return self.rec(out) if first.pair else out
        items = [first]
        while self.at(","):
            self.next()
            if self.at(close):
                break
            items.append(self.item(open_))
        self.expect(close)
        out = Py(open_ + ", ".join(items) + close)
        return self.rec(out) if first.pair else out

    def rec(self, d):
        """A dict mu makes is a Rec, so `d.k` reads the key k: `{}` is
        Rec(), `{'a': 1}` is Rec({'a': 1})."""
        self.need(helper="Rec")
        return Py(f"Rec({d})")

    def item(self, open_):
        if self.at("*") or (open_ == "{" and self.at("**")):
            star = self.next()[1]
            e = Py(f"{star}{self.expr()}")
            e.pair = star == "**"
            return e
        e = self.expr()
        if open_ == "{" and self.at(":"):
            self.next()
            v = self.arg() if self.lambda_ahead() else self.expr()
            e = Py(f"{e}: {v}")
            e.pair = True
        return e

    def collected(self, default, close):
        """{:list: k <- v for ...} applies `<- v` to the entry at k for each
        item, and is the dict. The operator is a push, a plain `=` or an
        augmented assignment: {:int: k += 1 for ...}. The result's
        `filling` is (helper, dict, pairs, op), so that right_side can bind
        the target to the dict before the fill reads it."""
        self.expect(":")
        mark = len(self.context.pending)
        key = self.expr()
        kind, op, line = self.next()[:3]
        if op not in ("<-", "=") and (kind != "OP" or op not in IN_PLACE):
            raise MuError(
                f"line {line}: expected <-, = or an operator like +=, got {op!r}"
            )
        val = self.expr()
        if not self.at("for"):
            raise MuError(f"line {line}: expected 'for' after {key} {op} {val}")
        pairs = f"(({key}, {val}){self.comprehension(mark)})"
        self.expect(close)
        d = f"defaultdict({default})"
        fn = None  # the operator function of an augmented assignment
        if op == "<-":
            helper = "_added" if default == "set" else "_pushed"
            self.need(helper=helper)
        elif op == "=":
            helper = "_stored"
            self.need(helper=helper)
        else:
            helper, fn = "_updated", IN_PLACE[op]
            self.need(f"from operator import {fn}", helper)
        out = Py(f"{helper}({d}, {pairs}{f', {fn}' if fn else ''})")
        out.filling = (helper, d, pairs, fn)
        return out

    def pushed(self, e):
        """The element of a comprehension may be a push: `[d[v] <- i for
        i, v in s]` appends i to d[v] for each item."""
        if not self.at("<-"):
            return e
        line = self.next()[2]
        e = Py(f"{e}.append({self.expr()})")
        if not self.at("for"):
            raise MuError(f"line {line}: a push in brackets needs a for")
        return e

    def comprehension(self, mark=None):
        """One or more `for target in iter [if cond]` clauses. mark: where
        the pending defs stood before the element was parsed, so a block
        lambda in it that reads a target is refused."""
        out, tgts = "", []
        line = self.peek()[2]
        while self.at("for"):
            self.next()
            tgt, wrap = self.target()
            tgts.append(tgt)
            self.expect("in")
            out += f" for {tgt} in {self.wrapped(self.or_(), wrap)}"
            while self.at("if"):
                self.next()
                out += f" if {self.or_()}"
        if mark is not None:
            self.hoisted_reads(mark, ", ".join(tgts), line)
        return out
