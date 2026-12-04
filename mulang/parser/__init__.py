"""The parser: mu source to Python, statement by statement."""

import ast

from .state import Context, Cursor, File
from .statements import Statements
from .definitions import Definitions
from .targets import Targets
from .expressions import Expressions
from .collections import Collections
from .calls import Calls


def mu_type(node):
    """A Python annotation written as a mu type."""
    if node is None:
        return None
    if isinstance(node, ast.Constant):
        if isinstance(node.value, str):  # a quoted annotation: 'Optional[Node]'
            return mu_type(ast.parse(node.value, mode="eval").body)
        return "none" if node.value is None else str(node.value)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        sides = [node.left, node.right]
        rest = [
            n for n in sides if not (isinstance(n, ast.Constant) and n.value is None)
        ]
        if len(rest) == 1:  # TreeNode | None
            return f"{mu_type(rest[0])}?"
    if isinstance(node, ast.Name):
        return {"None": "none"}.get(node.id, node.id)
    if isinstance(node, ast.Subscript):
        head = ast.unparse(node.value).split(".")[-1].lower()
        args = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
        if head == "list":
            return f"[{mu_type(args[0])}]"
        if head == "dict":
            return f"{{{mu_type(args[0])}: {mu_type(args[1])}}}"
        if head == "set":
            return f"{{{mu_type(args[0])}}}"
        if head == "tuple":
            return "(" + ", ".join(mu_type(a) for a in args) + ")"
        if head == "optional":
            return f"{mu_type(args[0])}?"
        if head == "callable":
            params = [mu_type(a) for a in args[0].elts]
            takes = params[0] if len(params) == 1 else "(" + ", ".join(params) + ")"
            return f"{takes} -> {mu_type(args[1])}"
    return ast.unparse(node)


# The message of `assert a op b`: both sides through `pprint.pformat`, on one
# line each when both fit, else each side indented under its own label.
SIDES = r"""(lambda l, r: f"left : {l.lstrip()}\nright: {r.lstrip()}" if "\n" not in l + r else f"left :\n{l}\nright:\n{r}")(*(__import__("textwrap").indent(__import__("pprint").pformat(v, width=__import__("shutil").get_terminal_size().columns - 2, sort_dicts=False), "  ") for v in (_l, _r)))"""


class Parser(Statements, Definitions, Targets, Expressions, Collections, Calls):
    """mu source to Python. Its state is in three named objects (state.py):
    the cursor in the source, what the output file needs, and the context
    at the current point in the code. Each mixin holds one part of the
    grammar; their methods call each other through self."""

    def __init__(self, src, primes=frozenset(), strings=frozenset()):
        self.cursor = Cursor(src, primes, strings)
        # the cursor's methods, bound here: the mixins call self.peek() and
        # the rest on every token, with no extra call in between
        c = self.cursor
        self.peek, self.at, self.next = c.peek, c.at, c.next
        self.expect, self.expect_kind = c.expect, c.expect_kind
        self.file = File()
        self.need = self.file.need
        self.context = Context()

    # read off the parser from outside mulang: leet's session, debugger and
    # assert messages

    @property
    def script_line(self):
        """Where the script starts."""
        return self.file.script_line

    @property
    def folds(self):
        """(op, from, if, block) for each fold, for folds() in asserts."""
        return self.file.folds
