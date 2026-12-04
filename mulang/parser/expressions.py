"""Expressions, from the ternary down to a primary."""

import re

from .. import helpers as _helpers
from ..lexer import (
    CONSTANTS,
    FOLDS,
    IDENTITY,
    KEYWORDS,
    MuError,
    NAME,
    NOT_ARGS,
    PREFIXED,
    PRIMED,
    Py,
    Reprime,
    STATEMENT_WORDS,
)
from ..helpers import BUILTIN_NAMES, helper_of


class Expressions:
    """A mixin of Parser."""

    def expr(self):
        if self.peek()[0] == "NAME" and self.at(":=", 1):
            name = self.next()[1]
            self.next()
            self.context.known[-1].add(name)
            return Py(f"{name} := {self.expr()}")
        e = self.or_()
        if self.at("?"):
            return self.ternary(e)
        if self.at("if") and (not self.at(":", 1) or self.given_ahead(1)):
            self.next()
            cond = self.or_()
            if e.orparts and not self.at("else"):
                return self.or_if(e.orparts, cond)
            self.expect("else")
            out = Py(f"{e} if {cond} else {self.expr()}")
            out.cond = True
            return out
        return e

    def ternary(self, cond):
        """`c ? a : b` is Python's `a if c else b`. It nests to the right:
        `c ? a : d ? b : e` is a when c, else b when d, else e. A conditional
        in the `a` branch is bracketed so Python reads it as the branch."""
        self.expect("?")
        a = self.arg() if self.lambda_ahead() else self.expr()
        self.expect(":")
        b = self.arg() if self.lambda_ahead() else self.expr()
        a = Py(f"({a})") if a.startswith("lambda") else a
        out = Py(f"{f'({a})' if a.cond else a} if {cond} else {b}")
        out.cond = True
        return out

    def or_if(self, parts, sentinel):
        """`x or d if v`: x, or d when x equals v. x is evaluated once."""
        x, d = parts
        if NAME.fullmatch(x):
            return Py(f"({d} if {x} == {sentinel} else {x})")
        return Py(f"({d} if (_v := {x}) == {sentinel} else _v)")

    def or_(self):
        e = self.and_()
        while self.at("or"):
            self.next()
            lhs, rhs = e, self.and_()
            e = Py(f"{lhs} or {rhs}")
            e.orparts = (lhs, rhs)
        return e

    def and_(self):
        e = self.not_()
        while self.at("and"):
            self.next()
            e = Py(f"{e} and {self.not_()}")
        return e

    def not_(self):
        if self.at("not"):
            self.next()
            return Py(f"not {self.not_()}")
        return self.cmp()

    def cmp(self):
        e = self.range_()
        while True:
            if (
                self.peek()[1] in ("==", "!=", "<", ">", "<=", ">=")
                and self.peek()[0] == "OP"
            ):
                op = self.next()[1]
            elif self.at("in"):
                self.next()
                op = "in"
            elif self.at("not") and self.at("in", 1):
                self.cursor.i += 2
                op = "not in"
            elif self.at("is"):
                self.next()
                op = "is"
                if self.at("not"):
                    self.next()
                    op = "is not"
                test = self.is_test(e)
                if test is not None:
                    e = Py(f"not {test}" if op == "is not" else test)
                    continue
            else:
                return e
            lhs, rhs = e, self.range_()
            e = Py(f"{lhs} {op} {rhs}")
            e.cmpparts = None if getattr(lhs, "cmpparts", None) else (lhs, op, rhs)

    def is_test(self, x):
        """`x is NAME`, NAME a bare name, as a test: a helper is called on
        x, `x is even` is `even(x)`; a name the file binds goes through
        `_is`, which at run time calls a function and tests identity on
        anything else, and so does the target of a comprehension the test
        is the element of, `[g is w for g, w in pairs]`, which is bound
        after it is read; a name nothing binds is a method of x, `c is digit`
        is `c.isdigit()`. None, true, false, self, a builtin, a helper
        class and anything that is not a bare name stay Python's `is`, the
        identity test, and so does a name in brackets, `x is (f)`. Returns
        None for those."""
        t = self.peek()
        name = t[1]
        if t[0] != "NAME" or name in KEYWORDS or name in IDENTITY:
            return None
        if self.peek(1)[1] in ("(", ".", "[") and self.peek(1)[0] == "OP":
            return None
        if any(name in names for names in self.context.known) or self.target_ahead(name):
            self.next()
            self.need(helper="_is")
            return f"_is({x}, {name})"
        if (name in _helpers.HELPERS and name not in self.file.imported) or name in self.file.native:
            if helper_of(self.file.native.get(name, name)).source.startswith("class "):
                return None
            self.next()
            self.file.bare.add(name)
            return f"{name}({x})"
        if name in BUILTIN_NAMES:
            return None
        self.next()
        return f"{x}.is{name}()"

    def target_ahead(self, name):
        """Whether a `for ... in` later on this line binds name where the
        expression here reads it: the clauses of the comprehension the
        expression is the element of, and of each comprehension around
        that one. A `for` inside a bracket opened after here is not one."""
        j, depth, low = self.cursor.i + 1, 0, 0
        while self.cursor.toks[j][0] not in ("NEWLINE", "EOF"):
            kind, v = self.cursor.toks[j][:2]
            if kind == "OP" and v in ("(", "[", "{"):
                depth += 1
            elif kind == "OP" and v in (")", "]", "}"):
                depth -= 1
                low = min(low, depth)
            elif v == "for" and kind in ("OP", "NAME") and depth == low:
                j += 1
                while self.cursor.toks[j][0] not in ("NEWLINE", "EOF") and self.cursor.toks[j][1] != "in":
                    if self.cursor.toks[j][:2] == ("NAME", name):
                        return True
                    j += 1
                continue
            j += 1
        return False

    def range_(self):
        """`lo..hi` and `lo..<hi`, with `by s` the step. An inclusive end
        moves one past hi the way the step goes: a literal step says which
        way at compile time, any other step is tested at run time."""
        e = self.bitor()
        if (self.at("..") and not self.repeat_ahead()) or self.at("..<"):
            inclusive = self.next()[1] == ".."
            hi = self.bitor()
            if self.at("by"):
                self.next()
                step = self.bitor()
                if not inclusive:
                    end = hi
                elif re.fullmatch(r"\(?-?\d+\)?", str(step)):
                    end = f"{hi} - 1" if "-" in str(step) else f"{hi} + 1"
                else:
                    end = f"{hi} + (1 if {step} > 0 else -1)"
                r = Py(f"range({e}, {end}, {step})")
                r.rng = (e, end, step)
                return r
            end = f"{hi} + 1" if inclusive else hi
            r = Py(f"range({e}, {end})")
            r.rng = (e, end)
            return r
        return e

    def binary(self, ops, operand):
        e = operand()
        while self.peek()[1] in ops and self.peek()[0] == "OP":
            op = self.next()[1]
            e = Py(f"{e} {op} {operand()}")
        return e

    def bitor(self):
        return self.binary(("|",), self.bitxor)

    def bitxor(self):
        return self.binary(("^",), self.bitand)

    def bitand(self):
        return self.binary(("&",), self.shift)

    def shift(self):
        return self.binary(("<<", ">>"), self.arith)

    def arith(self):
        e = self.term()
        while self.peek()[1] in ("+", "-") and self.peek()[0] == "OP":
            op = self.next()[1]
            e = Py(f"{e} {op} {self.term()}")
        return e

    def term(self):
        e = self.unary()
        while self.peek()[1] in ("*", "/", "//", "%", "@") and self.peek()[0] == "OP":
            op = self.next()[1]
            rhs = self.unary()
            a = e
            e = Py(f"{e} {op} {rhs}")
            if op == "/":
                e.div = (a, rhs)
        return e

    def unary(self):
        if self.at("-") or self.at("~"):
            op = self.next()[1]
            return Py(f"{op}{self.unary()}")
        if self.at("await"):
            self.next()
            return Py(f"await {self.unary()}")
        e = self.postfix()
        if self.at("**"):
            self.next()
            return Py(f"{e} ** {self.unary()}")
        return e

    def operand_next(self):
        """The next token can start an argument of a call without brackets."""
        t = self.peek()
        if t[0] in ("NUM", "STR"):
            return True
        if t[0] != "NAME" or t[1] in NOT_ARGS:
            return False
        if t[1] in FOLDS and (self.at("for", 1) or self.at("from", 1)):
            return False
        return not (t[1] == "first" and self.at("in", 2))

    def postfix(self, nested=False):
        """A call may drop its brackets when it has one argument: `f x` is
        f(x), `print len xs` is print(len(xs)), and it binds tighter than any
        operator, so `len xs - 1` is len(xs) - 1.

        A `for` after the argument makes it a generator: `set f y for y in
        xs` is set(f(y) for y in xs). The innermost call `f y` is the
        generator's element, so it leaves the `for` to the call around it."""
        kind = self.peek()[0]
        e = self.postfix_chain()
        # a name, or a method of a string: `", ".join parts`
        method = self.cursor.toks[self.cursor.i - 1][0] == "NAME" and self.cursor.toks[self.cursor.i - 2][1] == "."
        named = kind == "NAME" or kind == "STR" and method
        if named and self.operand_next():
            mark = len(self.context.pending)
            arg = self.postfix(nested=True)
            if self.at("for") and (arg.call or not nested):
                arg = Py(f"{arg}{self.comprehension(mark)}")
            out = self.special(e, [arg], [])
            out.call = True
            return out
        return e

    def postfix_chain(self):
        e = self.primary()
        while True:
            if self.at("("):
                e = self.call(e)
            elif self.at("["):
                self.next()
                idx = self.subscript()
                self.expect("]")
                e = Py(f"{e}[{idx}]")
            elif self.at("."):
                self.next()
                if self.peek()[0] == "NAME" and self.peek()[1] not in STATEMENT_WORDS:
                    e = Py(f"{e}.{self.next()[1]}")
                else:
                    e = Py(f"{e}.pop()")  # pop: `stack .` removes the last item
            else:
                return e

    def glued(self, num):
        """The token after the number num starts where num ends, and it is a
        name or `(`: `2x`, `2(a)`. A space between them is an error."""
        t = self.peek()
        if t[2] != num[2] or not (t[0] == "NAME" or t[1] == "("):
            return False
        if t[0] == "NAME" and (t[1] in NOT_ARGS or t[1] in KEYWORDS):
            return False  # `1if c else 0`
        return t[1].col == num[1].col + len(num[1])

    def subscript(self):
        """An index `i`, a slice `lo:hi:step` with parts optional, or several
        of them apart by commas: `x[:, -1]`, `x[..., :3]`."""
        items = [self.slice_item()]
        while self.at(","):
            self.next()
            if self.at("]"):
                items[-1] += ","
                break
            items.append(self.slice_item())
        return ", ".join(items)

    def slice_item(self):
        parts, cur = [], None
        while True:
            if self.at(":"):
                self.next()
                parts.append(cur or "")
                cur = None
            elif self.at("]") or self.at(","):
                parts.append(cur or "")
                break
            else:
                cur = self.starred()
        return ":".join(parts)

    def primary(self):
        t = self.peek()
        kind, val = t[0], t[1]
        if kind == "STR" and PREFIXED.match(val):
            name = val[: val.index("'")]
            at = (t[2], val.col)
            if name in set().union(*self.context.known) and at not in self.cursor.strings:
                raise Reprime(at)
        if kind == "STR":
            # adjacent strings are one, as in Python: "a" "b"
            parts = [self.next()[1]]
            while self.peek()[0] == "STR":
                parts.append(self.next()[1])
            return Py(" ".join(parts))
        if kind == "NUM":
            self.next()
            nxt = self.peek()
            if not self.glued(t):
                if nxt[0] == "NAME" and nxt[2] == t[2] and nxt[1] not in NOT_ARGS | KEYWORDS:
                    glue = "" if nxt[1][0] in "eE" else f"{val}{nxt[1]}, with no space, or "
                    raise MuError(f"line {t[2]}: write {glue}{val} * {nxt[1]}")
                return Py(val)
            # `2x` is 2 * x, `2(a + b)` is 2 * (a + b); `**` binds tighter,
            # so 2x**2 is 2 * x**2, and the product is one operand: 1/2x is
            # 1 / (2 * x)
            if nxt[0] == "NAME" and nxt[1][0] in "eE":
                raise MuError(
                    f"line {t[2]}: `{val}{nxt[1]}` reads as an exponent; write {val} * {nxt[1]}"
                )
            if nxt[0] == "NAME" and val == "0" and nxt[1][0] in "xXbBoO":
                raise MuError(
                    f"line {t[2]}: `0{nxt[1]}` reads as a hex, binary or octal number; write 0 * {nxt[1]}"
                )
            e = self.postfix_chain()
            if self.at("**"):
                self.next()
                e = Py(f"{e} ** {self.unary()}")
            return Py(f"({val} * {e})")
        if val == "..." and kind == "OP":
            self.next()
            return Py("...")
        if kind == "NAME" and self.peek(1)[0] == "PRIME":
            # `min_price'`: the new value of a bound name, on a value side
            self.next()
            self.next()
            self.file.primed.setdefault(val, t[2])
            return Py(PRIMED + val)
        if kind == "NAME":
            if val in FOLDS and (self.at("for", 1) or self.at("from", 1)):
                return self.fold()
            if val in FOLDS and self.fold_in_ahead():
                return self.fold_in()
            if val == "first" and self.peek(1)[0] == "NAME" and self.at("in", 2):
                return self.first()
            if val in KEYWORDS:
                raise MuError(f"line {t[2]}: unexpected {val!r}")
            if val == "memo":
                # `memo {n -> ...}`: a block lambda whose def is cached
                self.next()
                if not (self.at("{") and self.block_lambda_ahead()):
                    raise MuError(
                        f"line {t[2]}: memo goes before a name or a block `{{n ->`"
                    )
                return self.block_lambda(memo=True)
            if val == "mu":
                # the block lambda around it, by its hidden name
                if not self.context.mu:
                    raise MuError(f"line {t[2]}: mu names the block lambda around it; here there is none")
                self.next()
                return Py(self.context.mu[-1])
            self.next()
            if val == "inf":
                self.need("from math import inf")
            if (val in _helpers.HELPERS and val not in self.file.imported) or val in self.file.native:
                self.file.bare.add(val)
            return Py(CONSTANTS.get(val, val))
        if self.given_ahead():
            return self.given_call()
        if val == "(":
            self.next()
            if self.at(")"):
                self.next()
                return Py("()")
            mark = len(self.context.pending)
            parts = [self.pushed(self.item("("))]  # (*e, 1): a starred item
            if self.at("for"):  # a generator: (e for x in xs)
                gen = self.comprehension(mark)
                self.expect(")")
                return Py(f"({parts[0]}{gen})")
            one = False  # (x,) is a one-element tuple
            while self.at(","):
                self.next()
                if self.at(")"):
                    one = len(parts) == 1
                    break
                parts.append(self.item("("))
            self.expect(")")
            out = Py(f"({', '.join(parts)}{',' if one else ''})")
            if len(parts) == 1 and not one:  # `D = ({:int: ...})` binds D as the bare fill does
                out.filling = parts[0].filling
            return out
        if val == "[":
            return self.collection("[", "]")
        if val == "{":
            if self.block_lambda_ahead():
                return self.block_lambda()
            return self.collection("{", "}")
        raise MuError(f"line {t[2]}: unexpected {val or kind!r}")
