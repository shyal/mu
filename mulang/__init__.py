"""mu: a small language that transpiles to Python.

python -m mulang file.mu        print the Python
python -m mulang --fmt file.mu  print the file, formatted
python -m mulang -              read from standard input
python -m mulang --version      print the language version

The language is specified in spec/v<VERSION>.md, one file per version.

A mu file calls helpers by name, and the transpiler pastes each one's
source into the output. The language owns a few (RUNTIME); the rest
come from a profile, a Python file named by `[tool.mu] profile` in the
project's pyproject.toml, which registers them with `library` and
`environment`. See `profile`.
"""

from .lexer import (  # noqa: F401
    ALSO,
    AUGMENTED,
    BLANK,
    BLOCK_HEAD,
    Brackets,
    CONSTANTS,
    Col,
    Decorated,
    FOLDS,
    HEAD,
    HEAD_LINE,
    HEAD_START,
    Hoisted,
    IDENTITY,
    IN_PLACE,
    KEYWORDS,
    MuError,
    NAME,
    NOT_ARGS,
    PREFIXED,
    PRIMED,
    Py,
    Reprime,
    STATEMENT_WORDS,
    TOKEN,
    TRIPLE,
    TYPE_AFTER_Q,
    TargetError,
    VERSION,
    bang_head,
    bang_line,
    close_at,
    deeper_next,
    guard_colon,
    guard_head,
    more_guard,
    opens_block,
    tokenize,
    triple,
)
from .names import (  # noqa: F401
    CONVERT,
    DOC,
    TARGETS,
    assigned,
    bound,
    bound_fill,
    children,
    computed,
    conversion,
    converted,
    docstring,
    filled,
    flat,
    free_names,
    guarded,
    imported,
    is_memo,
    iterable,
    one_target,
    reads_of,
    rebound,
    ret_name,
    scalar,
    split_top,
    targets,
    yields,
)
from .helpers import (  # noqa: F401
    BUILTINS,
    BUILTIN_NAMES,
    DOCS,
    Helper,
    KEYED,
    MU_PATH,
    NATIVE,
    OPERATOR_ARGS,
    PATHS,
    RUNTIME,
    SCANS,
    SCAN_KEYWORDS,
    STAR_IMPORT,
    _HERE,
    _LOADING,
    _MODULES,
    _PROFILED,
    _Strip,
    _imports,
    _search_dirs,
    document,
    environment,
    find_module,
    global_names,
    helper_of,
    library,
    load_module,
    module_defs,
    mu_path,
    native_import,
    package_defs,
    profile,
    runtime_helper,
    stripped,
)
from .parser import (  # noqa: F401
    Parser,
    SIDES,
    mu_type,
)
from .emitter import (  # noqa: F401
    Emitter,
    INT_OPS,
    READS_ROWS,
    _transpile,
    bound_anywhere,
    compile_stmts,
    grid_defs,
    int_names,
    is_int,
    pair_indexed,
    param,
    parsed,
    spread,
    transpile,
)
from .formatter import (  # noqa: F401
    BLOCK_WORDS,
    ONE_LINE_DEF,
    TIGHT,
    WIDTH,
    align_cases,
    fmt,
    gap,
    guard_arrow,
    kept_breaks,
    mark_given,
    mark_ternaries,
    pop_dots,
    render,
    set_apart,
    split_inline,
    top_arrow,
    without_trailing_commas,
)
import sys as _sys
import types as _types

from . import helpers as _helpers


class _Module(_types.ModuleType):
    """mulang, with HELPERS, LEAN and REVISION kept in helpers.py, which
    rebinds them (transpile swaps HELPERS and LEAN for the length of a
    call; library and environment bump REVISION). mulang.HELPERS reads the
    current one there, and `mulang.LEAN = False` sets the one there."""


def _forwarded(name):
    return property(
        lambda _: getattr(_helpers, name), lambda _, v: setattr(_helpers, name, v)
    )


for _name in ("HELPERS", "LEAN", "REVISION"):
    setattr(_Module, _name, _forwarded(_name))
_sys.modules[__name__].__class__ = _Module
