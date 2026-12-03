"""A Pygments lexer for mu, for the docs site: Python's, plus mu's tokens.

A `'` directly after a letter, a digit or `_` is a prime (`m'`), not the
start of a string. `..` and `..<` are ranges, and dots after a value are a
repeat (`[]..`, `0...`), so `0..` is not the float `0.`. A number directly
before a name, `2x`, is a number and a name. Registered as `mu` through the pygments.lexers entry
point, so a ```mu block in the docs uses it."""

import re

from pygments.lexer import Lexer, do_insertions, inherit
from pygments.lexers.python import PythonLexer
from pygments.token import Generic, Number, Operator


class MuLexer(PythonLexer):
    name = "mu"
    aliases = ["mu"]
    filenames = ["*.mu"]

    tokens = {
        "expr": [
            (r"(?<=\w)'", Operator),
            (r"\.\.<|\.{2,}", Operator),  # a range, a repeat, the Ellipsis
            (r"!(?= )", Operator),  # a guard on a parameter, `n > 0! value`
            inherit,
        ],
        # `0..n`: the number ends before the dots
        "numbers": [(r"\d(?:_?\d)*(?=\.\.)", Number.Integer), inherit],
    }


class MuSessionLexer(Lexer):
    """A REPL session, as the reference writes its examples: `mu> ` and
    `..` start the lines of an input, read as mu, and any other line is
    what the REPL printed. The text of a `..` line starts in the column of
    the text after `mu> `."""

    name = "mu session"
    aliases = ["mu-session"]

    def get_tokens_unprocessed(self, text):
        mu = MuLexer(**self.options)
        code, insertions = "", []
        for m in re.finditer(r".*\n|.+$", text):
            line = m.group()
            prompt = re.match(r"mu> |\.\.(?:  |$)", line)
            if prompt:
                insertions.append((len(code), [(0, Generic.Prompt, prompt.group())]))
                code += line[prompt.end():]
                continue
            if code:
                yield from do_insertions(insertions, mu.get_tokens_unprocessed(code))
                code, insertions = "", []
            yield m.start(), Generic.Output, line
        if code:
            yield from do_insertions(insertions, mu.get_tokens_unprocessed(code))
