"""The parser's state, in named groups: where it is in the source (Cursor),
what the output file needs (File), and what is true at the current point
in the code (Context)."""

from contextlib import contextmanager

from ..lexer import MuError, tokenize
from ..names import imported
from ..helpers import helper_of


class Cursor:
    """Where the parser is in the source: the tokens, and the index of the
    next one. Backtracking saves `i` and sets it back."""

    def __init__(self, src, primes=frozenset(), strings=frozenset()):
        self.toks = tokenize(src, primes)
        self.primes = primes  # (line, column) of each `f'` read as a prime
        self.strings = strings  # (line, column) of an `f'` that stays a string
        self.i = 0

    def peek(self, k=0):
        return self.toks[min(self.i + k, len(self.toks) - 1)]

    def at(self, val, k=0):
        t = self.peek(k)
        return t[1] == val and t[0] in ("OP", "NAME")

    def next(self):
        t = self.toks[self.i]
        self.i += 1
        return t

    def expect(self, val):
        t = self.next()
        if t[1] != val:
            got = t[1] or t[0]
            raise MuError(f"line {t[2]}: expected {val!r}, got {got!r}", t[0] == "EOF")
        return t

    def expect_kind(self, kind):
        t = self.next()
        if t[0] != kind:
            got = t[1] or t[0]
            raise MuError(
                f"line {t[2]}: expected {kind.lower()}, got {got!r}", t[0] == "EOF"
            )
        return t[1]


class File:
    """What the output file needs, gathered over the whole parse: the
    emitter reads it to write the Python."""

    def __init__(self):
        self.imports = set()
        self.imported = set()  # the names Python imports bind
        self.helpers = []
        self.native = {}  # name -> NATIVE key, the names imported from mu modules
        self.bare = set()  # helper names used without a call: sort(ds, by=even)
        self.memo_used = False
        self.folds = []  # (op, from, if, block) for each fold, for folds() in asserts
        self.primed = {}  # name -> the first line that marks it with a prime
        self.at_line = {}  # id(stmt) -> the mu line it starts on, for the debugger
        self.hoisted = 0  # how many hidden defs are named so far: _mu1, _first2
        self.globals = []  # top-level assignments
        self.script = []  # the statements run after the defs
        self.script_line = None  # where the script starts
        self.docstring = None  # a string the file opens with, its __doc__

    def need(self, imp=None, helper=None):
        """Import imp, and paste helper with its deps and their imports."""
        if imp and not imported(imp) <= self.imported:  # the file imports it already
            self.imports.add(imp)
        if helper and helper not in self.helpers:
            h = helper_of(helper)
            for d in h.deps:
                self.need(helper=d)
            self.imports.update(h.imports)
            self.helpers.append(helper)


class Context:
    """What is true at the current point in the code. Each kind is entered
    and left with its own `with` block, which puts the outer value back on
    the way out, also when a parse fails and backtracks."""

    def __init__(self):
        self.known = [set()]  # names bound so far: the file's, then each open scope's
        self.mu = []  # the hidden name of each open block lambda, innermost last
        self.given = None  # the target of the `=` being parsed, for `:f(y)`
        self.gave = False  # whether its right side has used it
        self.reads = set()  # the names that target reads, once the right side used it
        self.pending = []  # Hoisted defs for the statement being parsed

    @contextmanager
    def scope(self, names=()):
        """A def, class, block lambda or comprehension: the names it binds
        are known inside it only."""
        self.known.append(set(names))
        try:
            yield
        finally:
            self.known.pop()

    @contextmanager
    def block_lambda(self, name):
        """A block lambda with the hidden name name: `mu` inside it is name.
        Its parameters come after, in a scope of their own."""
        self.mu.append(name)
        try:
            yield
        finally:
            self.mu.pop()

    @contextmanager
    def assignment(self, given):
        """The right side of `given = ...`, where `:f(y)` may use given; None
        for code where no target may be given."""
        held = self.given, self.gave
        self.given, self.gave = given, False
        try:
            yield
        finally:
            self.given, self.gave = held
