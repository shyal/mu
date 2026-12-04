"""Assignment targets and patterns."""

from ..lexer import MuError, Py, TargetError
from ..names import iterable


class Targets:
    """A mixin of Parser."""

    def repeat(self):
        """`for xs` with no `in`: the iterable of a loop that names no
        variable, or None when a target and `in` follow."""
        return None if self.names_a_target() else self.expr()

    def names_a_target(self):
        """True when a target and `in` come next, as in `for x in xs`."""
        start = self.cursor.i
        try:
            self.target()
            return self.at("in")
        except TargetError:
            return True
        except MuError:
            return False
        finally:
            self.cursor.i = start

    def target(self):
        """The names a loop binds, and how its iterable is wrapped: `x` or
        `a, b` (None, the iterable as written), `>i` ("range", the indices
        of the iterable), or `>i, x` ("enumerate", index and item). `>`
        marks the index and runs left to right; `<` marks it and runs right
        to left ("range_back", "enumerate_back"). `+p` ("scan") is the
        running sum of the items. A target with a mark has at most one
        index, one sum and one item pattern, in any order: `x, >i` is
        `>i, x`; `>i, +p` ("enumerate_scan", "enumerate_scan_back" with
        `<`); `x, +p` ("zip_scan"); `>i, x, +p` ("enumerate_zip_scan",
        "enumerate_zip_scan_back" with `<`)."""
        line = self.peek()[2]
        parts = []  # (mark, name or pattern); the mark of an item is ""
        while True:
            if self.at("~"):
                raise TargetError(
                    f"line {self.peek()[2]}: ~ no longer marks the index: "
                    "write >i for the index, <i for the index from the end"
                )
            if self.at(">") or self.at("<") or self.at("+"):
                mark = self.next()[1]
                parts.append((mark, self.expect_kind("NAME")))
            else:
                parts.append(("", self.pattern()))
            if not self.at(","):
                break
            self.next()
        if all(mark == "" for mark, _ in parts):
            return ", ".join(name for _, name in parts), None
        shown = ", ".join(mark + name for mark, name in parts)
        indices = [p for p in parts if p[0] in ("<", ">")]
        sums = [p for p in parts if p[0] == "+"]
        items = [k for k, p in enumerate(parts) if p[0] == ""]
        if len(indices) > 1 or len(sums) > 1:
            raise TargetError(
                f"line {line}: {shown}: a target has one index mark and one + mark"
            )
        if len(items) > 1:
            item = ", ".join(parts[k][1] for k in items)
            if items[-1] - items[0] + 1 == len(items):  # the items are side by side
                fixed = parts[: items[0]] + [("", f"({item})")] + parts[items[-1] + 1 :]
                raise TargetError(
                    f"line {line}: {shown}: write "
                    + ", ".join(mark + name for mark, name in fixed)
                )
            mark, name = next(parts[k] for k in range(items[0], items[-1]) if parts[k][0])
            raise TargetError(
                f"line {line}: {mark}{name} goes on the first or the last name: "
                f"the item is one pattern, write ({item})"
            )
        index = indices[0][1] if indices else None
        back = "_back" if indices and indices[0][0] == "<" else ""
        item = parts[items[0]][1] if items else None
        total = sums[0][1] if sums else None
        if total is None:
            if item is None:
                return index, "range" + back
            return f"{index}, {item}", "enumerate" + back
        if index is None:
            return (f"{item}, {total}", "zip_scan") if item else (total, "scan")
        if item is None:
            return f"{index}, {total}", "enumerate_scan" + back
        if back:
            return f"{index}, {item}, {total}", "enumerate_zip_scan_back"
        return f"{index}, ({item}, {total})", "enumerate_zip_scan"

    def wrapped(self, it, wrap):
        """The Python iterable of a loop, with the import its mark needs."""
        if wrap and "scan" in wrap:
            self.need("from itertools import accumulate")
        return iterable(it, wrap)

    def pattern(self):
        if self.at("("):
            self.next()
            parts = [self.pattern()]
            while self.at(","):
                self.next()
                parts.append(self.pattern())
            self.expect(")")
            return "(" + ", ".join(parts) + ")" if len(parts) > 1 else parts[0]
        return self.expect_kind("NAME")

    # expressions, lowest precedence first

    def exprlist(self, repeat=False):
        """Items apart by commas. With repeat, an item may end in dots, one
        copy of it per dot: `0..., 1..` is 0, 0, 0, 1, 1."""
        parts, counts = [self.starred()], [self.copies(repeat)]
        while self.at(","):
            self.next()
            if self.peek()[0] in ("NEWLINE", "EOF") or self.peek()[1] in ("=", ")"):
                parts[-1] += ","  # a trailing comma: `x = 1,` is a tuple
                break
            parts.append(self.starred())
            counts.append(self.copies(repeat))
        out = parts[0] if len(parts) == 1 else Py(", ".join(parts))
        if any(c > 1 for c in counts):
            out = Py(out)
            out.repeats = list(zip(parts, counts))
        return out

    def repeat_ahead(self):
        """The next token is dots that end an item: `[]..,` or `0...` at
        the end of the line."""
        t = self.peek()
        return (
            t[0] == "OP"
            and len(t[1]) >= 2
            and set(t[1]) == {"."}
            and (self.peek(1)[0] in ("NEWLINE", "EOF") or self.at(",", 1))
        )

    def copies(self, allowed):
        """The copies of the item just read: the count of its dots, else 1."""
        if not self.repeat_ahead():
            return 1
        t = self.next()
        if not allowed:
            raise MuError(f"line {t[2]}: `{t[1]}` repeats a value only on the right of `=`")
        return len(t[1])

    def starred(self):
        """An item of a comma list, which may unpack: `a, *rest = xs`."""
        if self.at("*"):
            self.next()
            return Py(f"*{self.expr()}")
        return self.expr()
