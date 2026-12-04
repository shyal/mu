"""The helpers a mu file may name: RUNTIME, the profile's library, mu modules."""

import ast
import builtins
import copy
import importlib.util
import inspect
import os
import re
import sys
from pathlib import Path
from typing import NamedTuple, Optional

from . import runtime
from .lexer import MuError


class Helper(NamedTuple):
    """A function, class or constant a mu file may name. Its source is
    pasted into the transpiled Python after its deps, with its imports at
    the top of the file. path and line say where it is defined."""

    imports: tuple
    deps: tuple
    source: str
    doc: str = ""
    path: Optional[str] = None
    line: Optional[int] = None


def runtime_helper(obj, imports=(), deps=()):
    """A RUNTIME helper written as plain Python in runtime.py: its source
    as it is there, the comment above it as its description, and
    go-to-definition opens that file."""
    doc = (inspect.getcomments(obj) or "").strip().removeprefix("# ")
    lines, first = inspect.getsourcelines(obj)
    source = "".join(lines).rstrip()
    return Helper(tuple(imports), tuple(deps), source, doc, inspect.getsourcefile(obj), first - 1)


# the helpers the language itself emits
RUNTIME = {
    "Grid": runtime_helper(runtime.Grid),
    "Rec": runtime_helper(runtime.Rec),
    "cache": runtime_helper(runtime.cache),
    "deep": runtime_helper(runtime.deep, imports=("import threading",)),
    "_by": runtime_helper(runtime._by),
    "_scan": runtime_helper(runtime._scan),
    "_diff": runtime_helper(runtime._diff),
    "_is": runtime_helper(runtime._is),
    "_each": runtime_helper(runtime._each, deps=("_by",)),
    "_pushed": runtime_helper(runtime._pushed),
    "_added": runtime_helper(runtime._added),
    "_updated": runtime_helper(runtime._updated),
    "_stored": runtime_helper(runtime._stored),
}

HELPERS = dict(RUNTIME)  # name -> Helper: RUNTIME plus the profile's library
# the calls whose `by=` is Python's `key=`
KEYED = ("sort", "max", "min", "nlargest", "nsmallest", "groupby")
# a bare operator as a call argument, `scan(+, xs)` or `diff(>, xs)`: the
# function of the operator module it names
OPERATOR_ARGS = {
    "+": "add", "-": "sub", "*": "mul", "/": "truediv", "//": "floordiv",
    "%": "mod", "**": "pow", "&": "and_", "|": "or_", "^": "xor",
    "<": "lt", "<=": "le", ">": "gt", ">=": "ge", "==": "eq", "!=": "ne",
}  # fmt: skip
# scan and diff take the same arguments, (op, xs) and these keywords: diff
# undoes scan, so `diff(-, scan(+, xs))` is xs for every combination of them
SCANS = ("scan", "diff")
SCAN_KEYWORDS = ("type", "initial", "reverse")
BUILTIN_NAMES = frozenset(dir(builtins))
BUILTINS = {}  # name -> object: what the run time preloads, never pasted
PATHS = []  # extra sys.path entries the profile's code lives under, for the ide
DOCS = []  # markdown files whose ```python blocks document the library, for the ide
REVISION = 0  # bumped by library and environment, so caches can follow


def _imports(tree):
    """alias -> the import line that binds it, for a module's top-level
    imports of other packages. Imports from the helper's own package are
    left out: those names are helpers themselves."""
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Import):
            for a in node.names:
                out[a.asname or a.name.split(".")[0]] = f"import {a.name}" + (
                    f" as {a.asname}" if a.asname else ""
                )
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            for a in node.names:
                out[a.asname or a.name] = f"from {node.module} import {a.name}" + (
                    f" as {a.asname}" if a.asname else ""
                )
    return out


class _Strip(ast.NodeTransformer):
    """Annotations and docstrings out: the pasted source stays small and
    needs no typing imports."""

    def _body(self, node):
        body = node.body
        if (
            body
            and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)
        ):
            body = body[1:]
        kept = [self.visit(s) for s in body]
        node.body = [s for s in kept if s is not None] or [ast.Pass()]
        return node

    def visit_FunctionDef(self, node):
        node.returns = None
        args = node.args
        for a in args.posonlyargs + args.args + args.kwonlyargs:
            a.annotation = None
        for a in (args.vararg, args.kwarg):
            if a is not None:
                a.annotation = None
        return self._body(node)

    def visit_ClassDef(self, node):
        node.bases = [
            b.value if isinstance(b, ast.Subscript) else b for b in node.bases
        ]
        return self._body(node)

    def visit_AnnAssign(self, node):
        if node.value is None:
            return None
        return ast.Assign([node.target], node.value, lineno=node.lineno)


def stripped(node):
    """A def, class or assignment as source, without annotations or docstrings."""
    node = _Strip().visit(copy.deepcopy(node))
    ast.fix_missing_locations(node)
    return ast.unparse(node)


def library(module, *names):
    """Register helpers from a module: the names given, or every public
    def and class, each with the module-level names it uses (private
    helpers, constants) and, through their own modules, the names it
    imports from its package. Returns the names registered."""
    global REVISION
    path = inspect.getsourcefile(module)
    tree = ast.parse(inspect.getsource(module))
    # a module written in mu (pydsa imports one through mu, and sets
    # __mu__): go-to-definition opens the .mu, at the line of the def
    written = Path(getattr(module, "__mu__", None) or Path(path).with_suffix(".mu"))
    lines = written.read_text().split("\n") if written.is_file() else None
    top = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            top[node.name] = node
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            if isinstance(node.targets[0], ast.Name):
                top[node.targets[0].id] = node
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            if isinstance(node.target, ast.Name):
                top[node.target.id] = node
    imports = _imports(tree)
    constants = (ast.Assign, ast.AnnAssign)
    local = [n for n, node in top.items() if not isinstance(node, constants)]
    todo = list(names) or [n for n in local if not n.startswith("_")]
    done = []
    while todo:
        name = todo.pop(0)
        if name in HELPERS:
            continue
        if name not in top:
            obj = getattr(module, name)  # imported from a sibling module
            library(sys.modules[obj.__module__], name)
            continue
        node = top[name]
        source = stripped(node)
        free = {n.id for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Name)}
        free.discard(name)
        deps = tuple(sorted(n for n in free if n in top))
        # a name imported from a sibling module of the package: a helper too
        siblings = [
            n
            for n in free
            if n not in top
            and n not in imports
            and n not in dir(builtins)
            and hasattr(module, n)
            and getattr(getattr(module, n), "__module__", None)
        ]
        deps += tuple(sorted(siblings))
        imps = tuple(sorted(imports[n] for n in free if n in imports))
        doc = ""
        if not isinstance(node, constants):
            doc = (ast.get_docstring(node) or "").split("\n", 1)[0].strip()
        at = (path, node.lineno - 1)
        if lines is not None:
            head = re.compile(rf"^(?:async )?(?:def|class) {name}\b|^{name} =")
            line = next((k for k, ln in enumerate(lines) if head.match(ln)), None)
            if line is not None:
                at = (str(written), line)
        HELPERS[name] = Helper(imps, deps, source, doc, *at)
        done.append(name)
        todo += [d for d in deps if d not in HELPERS]
    REVISION += 1
    return done


# mu modules: `from m import a, b` where m.mu is found reads the defs from
# that file, transpiled, and pastes the ones the file calls, as a library
# helper is pasted. A file's own directory is searched first, then the
# working directory, then $MUPATH, then the directories in MU_PATH.
MU_PATH = []  # directories a profile adds with mu_path
NATIVE = {}  # "<path>:<name>" -> Helper, every def of every mu module read
_MODULES = {}  # path -> (mtime, {name: key}), the names each module defines
_LOADING = []  # the modules being read, to refuse an import cycle
_HERE = []  # the directory of each file being transpiled, innermost last
LEAN = True  # a `[[T]]` parameter is wrapped in Grid only where the body may index it by a pair


def mu_path(*dirs):
    """Add directories to search for mu modules."""
    global REVISION
    for d in dirs:
        if str(d) not in MU_PATH:
            MU_PATH.append(str(d))
    REVISION += 1


def helper_of(key):
    """The Helper for a name in HELPERS or a key in NATIVE."""
    return HELPERS[key] if key in HELPERS else NATIVE[key]


def _search_dirs(here=None):
    dirs = ([here] if here else _HERE[-1:]) + [os.getcwd()]
    dirs += [d for d in os.environ.get("MUPATH", "").split(os.pathsep) if d]
    return dirs + MU_PATH


def find_module(name, here=None):
    """The path of the mu module `name` (a.b is a/b.mu), or None. here is
    the importing file's directory; the innermost transpile's by default."""
    rel = Path(*name.split(".")).with_suffix(".mu")
    for d in _search_dirs(here):
        if (Path(d) / rel).is_file():
            return (Path(d) / rel).resolve()
    return None


STAR_IMPORT = re.compile(r"^from \.(\w+) import \*", re.M)


def package_defs(name, here=None):
    """{name: key in NATIVE} for what the package `name` re-exports from its
    mu modules, or None when `name` is no such package. The package is a
    directory with an __init__.py whose lines `from .m import *` name mu
    modules m.mu beside it; a later line wins, as in Python."""
    rel = Path(*name.split(".")) / "__init__.py"
    for d in _search_dirs(here):
        init = Path(d) / rel
        if not init.is_file():
            continue
        out = {}
        for m in STAR_IMPORT.finditer(init.read_text()):
            sub = init.parent / f"{m.group(1)}.mu"
            if sub.is_file():
                out.update(load_module(sub))
        return out or None
    return None


def module_defs(name, here=None):
    """{name: key in NATIVE} for the mu module or mu package `name` names,
    or None when it is neither."""
    path = find_module(name, here)
    return load_module(path) if path else package_defs(name, here)


def load_module(path):
    """{name: key in NATIVE} for the defs, classes and constants a mu module
    defines; its script (tests under the defs) is not part of it. Read again
    when the file changes."""
    from .emitter import parsed, transpile  # imported here: that module imports this one
    from .parser import Parser  # imported here: that module imports this one
    path = Path(path).resolve()
    mtime = path.stat().st_mtime
    if path in _MODULES and _MODULES[path][0] == mtime:
        return _MODULES[path][1]
    if path in _LOADING:
        chain = " -> ".join(p.name for p in _LOADING[_LOADING.index(path) :])
        raise MuError(f"an import cycle: {chain} -> {path.name}")
    _LOADING.append(path)
    try:
        src = path.read_text()
        code, origin = transpile(src, mapped=True, path=path)
        script = parsed(src, Parser.program)[0].file.script_line
    except MuError as err:
        raise MuError(f"{path.name}: {err}") from None
    finally:
        _LOADING.pop()
    tree = ast.parse(code)
    top = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            top[node.name] = node
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            target = node.targets[0] if isinstance(node, ast.Assign) else node.target
            if isinstance(target, ast.Name) and getattr(node, "value", None):
                top[target.id] = node
    imports = _imports(tree)
    exported = {}
    found = {}
    for name, node in top.items():
        line = origin[node.lineno - 1]
        source = stripped(node)
        free = {n.id for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Name)}
        free.discard(name)
        found[name] = (node, line, source, free)
    # a name under the script is no part of the module, and neither is a def
    # that uses one: pasted alone it would call a name nothing defines
    left = {n for n, (_, line, _, _) in found.items() if line is not None and script is not None and line >= script}
    while True:
        more = {n for n, (_, _, _, free) in found.items() if n not in left and free & left}
        if not more:
            break
        left |= more
    for name, (node, line, source, free) in found.items():
        if name in left:
            continue
        deps = tuple(f"{path}:{n}" for n in sorted(free) if n in top)
        imps = tuple(sorted(imports[n] for n in free if n in imports))
        doc = ""
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            doc = (ast.get_docstring(node) or "").split("\n", 1)[0].strip()
        at = (str(path), line - 1) if line is not None else (None, None)
        NATIVE[f"{path}:{name}"] = Helper(imps, deps, source, doc, *at)
        if line is not None:
            exported[name] = f"{path}:{name}"
    _MODULES[path] = (mtime, exported)
    return exported


def native_import(line, at):
    """{name: key} for an import line that names a mu module, else None."""
    if line.startswith("import "):
        for name in line[7:].split(","):
            if find_module(name.split(" as ")[0].strip()):
                raise MuError(
                    f"line {at}: {name.strip()} is a mu module; write `from {name.strip()} import` and the names"
                )
        return None
    module, names = line[5:].split(" import ", 1)
    if module.startswith("."):
        return None  # relative: an import inside a Python package
    path = find_module(module.strip())
    if path is None:
        # a package: a name its mu modules define is read from that module,
        # and a line naming anything else stays a Python import
        defined = package_defs(module.strip())
        wanted = [n.strip() for n in names.strip("() ").split(",")]
        if defined is None or not all(n in defined for n in wanted):
            return None
        return {n: defined[n] for n in wanted}
    defined = load_module(path)
    out = {}
    for name in (n.strip() for n in names.strip("() ").split(",")):
        if name == "*" or " as " in name:
            raise MuError(f"line {at}: a mu import names each def, with no `*` or `as`")
        if name not in defined:
            raise MuError(f"line {at}: {path.name} defines no {name}")
        out[name] = defined[name]
    return out


def environment(objects):
    """Register names the run time preloads, name -> object, so the ide
    completes and documents them. They are never pasted."""
    global REVISION
    BUILTINS.update(objects)
    REVISION += 1


def document(path):
    """Register a markdown file documenting the library: every line of its
    ```python blocks that starts with a helper's name, `call  # what it
    gives`, is that helper's hover text in the ide."""
    global REVISION
    DOCS.append(str(path))
    REVISION += 1


_PROFILED = set()


def profile(root=None):
    """Load the project's profile: `[tool.mu] profile` in <root>/pyproject.toml
    names a Python file under root, or an importable module, that calls
    library and environment. Once per root; a root without one changes
    nothing."""
    root = Path(root or os.getcwd()).resolve()
    if root in _PROFILED:
        return
    _PROFILED.add(root)
    pyproject = root / "pyproject.toml"
    if not pyproject.exists():
        return
    try:
        import tomllib
    except ImportError:  # Python 3.10
        import tomli as tomllib
    name = (
        tomllib.loads(pyproject.read_text())
        .get("tool", {})
        .get("mu", {})
        .get("profile")
    )
    if not name:
        return
    target = root / name
    if target.exists():
        if target.stem in sys.modules:
            return
        spec = importlib.util.spec_from_file_location(target.stem, target)
        module = importlib.util.module_from_spec(spec)
        sys.modules[target.stem] = module
        spec.loader.exec_module(module)
    else:
        importlib.import_module(name)


def global_names():
    """Names a value side of an assignment may read without binding them."""
    out = set(dir(builtins)) | set(HELPERS) | {"inf", "self"}
    return out | {"ascii_lowercase", "ascii_uppercase", "ascii_letters"}


# Python annotations as mu types
