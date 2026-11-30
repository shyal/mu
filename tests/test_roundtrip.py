"""roundtrip: comments through a translator, the helpers mu pastes taken
out of its Python again, and the check that a buffer parses."""

import ast
import textwrap

import pytest

from mulang import MuError, transpile
from mulang.roundtrip import check, keep_comments, without_helpers


def d(s):
    return textwrap.dedent(s).lstrip("\n")


def unparse(py):
    """A translator built on the syntax tree: every comment gone."""
    return ast.unparse(ast.parse(py)) + "\n"


def test_mu_comments_reach_python():
    mu = d("""
        # mu 0.22

        # top
        def f(xs)
          # first
          d = {}  # trailing
          for >i, x in xs
            # in the loop
            d[x] = (i,
              x)  # inside brackets
            # end of the loop
          # before return
          return d
        # the end
        """)
    py = keep_comments(mu, transpile)
    check(py)
    for c in ["# top", "# first", "# in the loop", "# end of the loop", "# before return", "# the end"]:
        assert c in py
    assert "d = Rec()  # trailing" in py
    assert "d[x] = (i, x)  # inside brackets" in py
    lines = py.splitlines()
    # a comment keeps its block: four spaces a level in the Python
    assert "        # end of the loop" in lines
    assert "    # before return" in lines
    assert "# mu 0.22" not in py


def test_python_comments_through_a_tree_translator():
    py = d('''
        def f(xs):
            total = 0  # trailing
            for x in xs:  # header
                # in the loop
                total += x
            if total:
                pass
            # before else
            else:
                # only a comment
                pass
            return total
        ''')
    out = keep_comments(py, unparse)
    check(out)
    assert "total = 0  # trailing" in out
    assert "for x in xs:  # header" in out
    assert "        # only a comment" in out.splitlines()
    # before an else a statement goes in the block above it
    assert "        # before else" in out.splitlines()


def test_a_block_of_comments_alone_gets_a_pass():
    py = d("""
        def f(x):
            # write it here
            pass
        """)
    out = keep_comments(py, lambda c: unparse(c).replace("    pass\n", ""))
    check(out)
    assert out.splitlines() == ["def f(x):", "    # write it here", "    pass"]


def test_a_comment_on_a_decorator_goes_above_it():
    py = d("""
        @cache  # memo
        def f(n):
            return n
        """)
    out = keep_comments(py, unparse)
    check(out)
    assert out.splitlines()[0] == "# memo"


def test_a_dropped_marker_is_an_error():
    with pytest.raises(ValueError):
        keep_comments("x = 1  # one\n", lambda c: "x = 1\n")


def test_without_helpers_gives_back_the_mu():
    mu = d("""
        # mu 0.22

        def f(xs)
          seen = {}
          for x in xs
            seen[x] = {'n': 1}
          return seen
        """)
    py = transpile(mu)
    assert "class Rec" in py
    plain = without_helpers(py)
    assert "Rec" not in plain
    assert "seen = {}" in plain and "seen[x] = {'n': 1}" in plain


def test_without_helpers_keeps_a_class_of_the_same_name_that_differs():
    py = "class Rec(dict):\n    pass\n\nx = Rec()\n"
    assert without_helpers(py) == py  # and its calls stay calls


def test_check():
    check("# mu 0.22\n\ndef f(x)\n  return x\n")
    check("def f(x):\n    return x\n")
    with pytest.raises(MuError):
        check("# mu 0.22\n\ndef f(x):\n  try:\n    return x\nexcept E:\n  pass\n")
    with pytest.raises(SyntaxError):
        check("def f(x)\n    return x\n")
