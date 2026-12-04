"""def, class and memo, their guards and cases, and types."""

from ..lexer import CONSTANTS, KEYWORDS, MuError, Py, TYPE_AFTER_Q
from ..names import children, guarded, ret_name
from ..helpers import global_names


class Definitions:
    """A mixin of Parser."""

    def def_stmt(self):
        self.expect("def")
        name = Py(self.expect_kind("NAME"))
        self.expect("(")
        params, keyword_only, bangs = [], False, []
        while not self.at(")"):
            if self.bang_ahead():
                # `cap >= 0! -inf`: a guard on the parameter
                p, bang = self.param_guard([q for q, _ in params])
                params.append((Py(p), None))
                bangs.append(bang)
                if not self.at(")"):
                    self.expect(",")
                continue
            star = self.next()[1] if self.at("*") or self.at("**") else ""
            if star == "*" and (self.at(",") or self.at(")")):
                # a bare `*`: the parameters after it are named in the call
                p = Py("")
                p.star, keyword_only = "*", True
                params.append((p, None))
                if not self.at(")"):
                    self.expect(",")
                continue
            p = Py(self.expect_kind("NAME"))
            p.star = star
            keyword_only = keyword_only or star == "*"
            t = None
            if self.at(":"):
                self.next()
                t = self.type()
            if self.at("=") and not star:
                # a default: `by=x -> x`, `reverse: bool = false`
                self.next()
                p.default = self.arg()
            elif not star and not keyword_only and any(
                q.default is not None for q, _ in params
            ):
                raise MuError(
                    f"line {self.peek()[2]}: `{p}` needs a default, as the parameters before it have one"
                )
            params.append((p, t))
            if not self.at(")"):
                self.expect(",")
        self.expect(")")
        ret, guard = None, None
        self.context.known[-1].add(name)
        with self.context.scope(p for p, _ in params):
            if self.at("->"):
                self.next()
                # a bare `->` ends the head: no type and no guard
                bare = self.peek()[0] == "NEWLINE"
                ahead = None if bare else self.guard_ahead()
                if ahead != "guard" and not bare:
                    ret = self.type()
                if ahead == "typed":
                    self.expect(",")
                if ahead:
                    guard = self.guard()
            body = guarded(bangs + (guard or []), self.block())
        if len([s for s in body if ret_name([s])]) > 1:
            raise MuError(f"{name} has more than one ret line")
        if any(ret_name(b) for s in body for b in children(s)):
            raise MuError("a ret line must be a line of the def's own body")
        return ("def", name, params, ret, body)

    def class_stmt(self):
        """`class Name`, or `class Name extends Base`, then its body: defs,
        which are its methods, and assignments, its attributes."""
        line = self.expect("class")[2]
        name = self.expect_kind("NAME")
        base = None
        if self.at("extends"):
            self.next()
            bases = [self.dotted()]
            while self.at(","):
                self.next()
                bases.append(self.dotted())
            base = ", ".join(bases)
        self.context.known[-1].add(name)
        with self.context.scope():
            body = self.block()
        if any(s[0] == "class" for s in body):
            raise MuError(f"line {line}: a class holds no class")
        return ("class", name, base, body)

    def dotted(self):
        """A dotted name: `nn.Module`."""
        name = self.expect_kind("NAME")
        while self.at("."):
            self.next()
            name += "." + self.expect_kind("NAME")
        return name

    def memo_stmt(self):
        self.expect("memo")
        self.file.memo_used = True
        self.need(helper="cache")
        self.need("import sys")
        self.need(helper="deep")
        name = self.expect_kind("NAME")
        self.expect("(")
        params, types, bangs = [], [], []
        while not self.at(")"):
            if self.bang_ahead():
                p, bang = self.param_guard(params)
                params.append(p)
                types.append(None)
                bangs.append(bang)
                if not self.at(")"):
                    self.expect(",")
                continue
            params.append(self.expect_kind("NAME"))
            t = None
            if self.at(":"):  # `memo f(i: int)`, as in a def
                self.next()
                t = self.type()
            types.append(t)
            if not self.at(")"):
                self.expect(",")
        self.expect(")")
        self.context.known[-1].add(name)
        if not self.at("="):  # block form: a def, cached, with the head of a def
            with self.context.scope(params):
                ret, guard = None, None
                if self.at("->"):
                    self.next()
                    # a bare `->` ends the head: no type and no guard
                    bare = self.peek()[0] == "NEWLINE"
                    ahead = None if bare else self.guard_ahead()
                    if ahead != "guard" and not bare:
                        ret = self.type()
                    if ahead == "typed":
                        self.expect(",")
                    if ahead:
                        guard = self.guard()
                body = guarded(bangs + (guard or []), self.block())
            if any(ret_name([s]) for s in body):
                raise MuError(f"memo {name} cannot have a ret line")
            return ("def", name, list(zip(params, types)), ret, body, "memo")
        if any(types):
            raise MuError(
                f"line {self.peek()[2]}: memo {name} with cases takes no types;"
                " give it a body to type it"
            )
        if bangs:
            raise MuError(
                f"line {self.peek()[2]}: memo {name} with cases takes no guards"
                " on its parameters; give it a body"
            )
        self.expect("=")
        cases = []
        if self.peek()[0] != "NEWLINE":
            cases.append((None, self.expr()))
            self.expect_kind("NEWLINE")
            return ("memo", name, params, cases)
        self.expect_kind("NEWLINE")
        self.expect_kind("INDENT")
        cases = self.cases()
        self.expect_kind("DEDENT")
        return ("memo", name, params, cases)

    def bang_ahead(self, k=0):
        """Whether the parameter that starts k tokens ahead has a guard,
        `condition! value`: a `!` outside brackets before the `,`, the `)`
        or the `->` that ends the parameter."""
        j, depth = self.cursor.i + k, 0
        while True:
            kind, val = self.cursor.toks[j][:2]
            if kind != "OP":
                if kind in ("NEWLINE", "INDENT", "DEDENT", "ALSO", "EOF"):
                    return False
            elif val in ("(", "[", "{"):
                depth += 1
            elif val in (")", "]", "}"):
                depth -= 1
                if depth < 0:
                    return False
            elif depth == 0 and val in (",", "->"):
                return False
            elif depth == 0 and val == "!":
                return True
            j += 1

    def param_guard(self, declared):
        """`condition! value`, a guard on a parameter: the function runs
        its body when the condition holds, and returns the value when it
        does not. The parameter is the first name in the condition that is
        not a builtin or a helper. Returns the parameter and the guard, a
        statement of the body. declared is the parameters before this
        one."""
        line, j, name = self.peek()[2], self.cursor.i, None
        skip = KEYWORDS | set(CONSTANTS) | global_names()
        while not (self.cursor.toks[j][0] == "OP" and self.cursor.toks[j][1] == "!"):
            kind, val = self.cursor.toks[j][:2]
            dotted = j > self.cursor.i and self.cursor.toks[j - 1][1] == "."
            if kind == "NAME" and not dotted and val not in skip:
                name = str(val)
                break
            j += 1
        if name is None:
            raise MuError(
                f"line {line}: the condition of a guard on a parameter names the"
                " parameter: `n > 0! value`"
            )
        if name in declared:
            raise MuError(
                f"line {line}: {name} is a parameter already; put its second"
                " guard after the `->`, as `guard: value`"
            )
        with self.context.scope(set(declared) | {name}):
            cond = self.expr()
            self.expect("!")
            if self.at(",") or self.at(")") or self.at("->"):
                raise MuError(f"line {line}: a guard on a parameter needs a value: `condition! value`")
            val = self.expr()
        test = f"not {cond}" if cond == name else f"not ({cond})"
        return name, ("if", [(Py(test), [("return", val)])], None)

    def guard_ahead(self):
        """What follows the `->` of a head, when the head has a guard and
        a block under it: "guard" for `guard: value`, "typed" for `T, guard:
        value`, a return type first. None for a head with no guard: no `:`
        outside brackets that answers no `?`, or no block under the line,
        as in `def f(x) -> int: return x`."""
        j, depth, asks, comma = self.cursor.i, 0, 0, False
        while True:
            kind, val = self.cursor.toks[j][:2]
            if kind == "EOF" or (depth == 0 and kind == "NEWLINE"):
                return None
            if kind == "OP" and val in "([{":
                depth += 1
            elif kind == "OP" and val in ")]}":
                depth -= 1
                if depth < 0:
                    return None
            elif kind == "OP" and depth == 0 and val == "?":
                # `int?` ends a type; any other `?` asks for a `:`
                asks += self.cursor.toks[j + 1][1] not in TYPE_AFTER_Q
            elif kind == "OP" and depth == 0 and val == ",":
                comma = True
            elif kind == "OP" and depth == 0 and val == ":":
                if not asks:
                    break
                asks -= 1
            j += 1
        while not (depth == 0 and self.cursor.toks[j][0] == "NEWLINE"):
            kind, val = self.cursor.toks[j][:2]
            if kind == "EOF":
                return None
            depth += kind == "OP" and val in "([{"
            depth -= kind == "OP" and val in ")]}"
            if depth < 0:
                return None
            j += 1
        if self.cursor.toks[j + 1][0] != "INDENT":
            return None
        return "typed" if comma else "guard"

    def guard(self):
        """`guard: value` in a head: the function returns the value when
        the guard holds, and runs its body when it does not. Each line `->
        guard: value` under the head is one more guard, tried in order."""
        guards = [self.one_guard()]
        while self.peek()[0] == "ALSO":
            self.next()
            guards.append(self.one_guard())
        return guards

    def one_guard(self):
        line = self.peek()[2]
        guard = self.expr()
        self.expect(":")
        if self.peek()[0] in ("NEWLINE", "ALSO"):
            raise MuError(f"line {line}: a guard in a head needs a value: `guard: value`")
        return ("if", [(guard, [("return", self.exprlist())])], None)

    def cases(self):
        """`| guard -> value` lines, one case each; `| ->`, no guard, and
        `| else ->` match everything. (guard, value) for each, the guard None
        for those."""
        cases = []
        while self.at("|"):
            self.next()
            guard = None
            if self.at("else"):
                self.next()
            elif not self.at("->"):
                guard = self.expr()
            self.expect("->")
            cases.append((guard, self.expr()))
            self.expect_kind("NEWLINE")
        return cases

    def cases_body(self, cases):
        """A case list as the body of a def: each guarded case returns its
        value when the guard holds, an else case is the value."""
        body = []
        for guard, val in cases:
            if guard is None:
                body.append(("expr", val))
                break
            body.append(("if", [(guard, [("return", val)])], None))
        return body

    def type(self):
        """[T] list, {K: V} dict, {T} set, (A, B) tuple, T? optional,
        A -> B or (A, B) -> C function; any other name passes through."""
        t = self.base_type()
        while self.at("|"):  # int | str, Python's union
            self.next()
            t = Py(f"{t} | {self.base_type()}")
        if self.at("->") and not self.at("NEWLINE", 1):
            self.next()
            self.need("from typing import Callable")
            args = ", ".join(t.parts) if t.parts is not None else t
            return Py(f"Callable[[{args}], {self.type()}]")
        return t

    def base_type(self):
        if self.at("["):
            self.next()
            inner = self.type()
            self.expect("]")
            t = Py(f"list[{inner}]")
        elif self.at("{"):
            self.next()
            key = self.type()
            if self.at(":"):
                self.next()
                t = Py(f"dict[{key}, {self.type()}]")
            else:
                t = Py(f"set[{key}]")
            self.expect("}")
        elif self.at("("):
            self.next()
            parts = [self.type()]
            while self.at(","):
                self.next()
                parts.append(self.type())
            self.expect(")")
            t = Py(f"tuple[{', '.join(parts)}]")
            t.parts = parts
        elif self.peek()[0] == "STR":  # a class not defined yet: "GPT"
            t = Py(self.next()[1])
        else:
            name = self.dotted()
            t = Py({"char": "str", "none": "None"}.get(name, name))
            if self.at("["):  # a Python generic: Optional[str], Tensor[...]
                self.next()
                # Callable[[A, B], C]: its first argument is a list of types
                args = [self.generic_arg(name.split(".")[-1] == "Callable")]
                while self.at(","):
                    self.next()
                    args.append(self.generic_arg())
                self.expect("]")
                t = Py(f"{t}[{', '.join(args)}]")
        if self.at("?"):
            self.next()
            self.need("from typing import Optional")
            t = Py(f"Optional[{t}]")
        return t

    def generic_arg(self, types=False):
        """An argument of a Python generic: a type, or `...` as in
        Tuple[int, ...]. With types, `[A, B]` is a list of types, the
        parameters of Callable[[A, B], C]; elsewhere `[A]` is mu's list."""
        if self.at("..."):
            self.next()
            return Py("...")
        if types and self.at("["):
            self.next()
            args = [] if self.at("]") else [self.type()]
            while self.at(","):
                self.next()
                args.append(self.type())
            self.expect("]")
            return Py(f"[{', '.join(args)}]")
        return self.type()
