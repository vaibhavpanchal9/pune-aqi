"""A test for the package aqi/ as a whole: every module of it can be imported, and every import in it finds its name.

    pytest tests/test_package.py -v

Since 26 December 2026 the scripts that are not live lie in aqi/ (docs/decisions.md, 2026-12-26). Seven of them have
no test of their own, and none of the seven may be started as a check: they write to the cloud database, ask OpenAQ
or write over kept results. A wrong import in one of them would show only on the day somebody starts it.

Importing a module is not starting it. An import runs the top of the file: its imports, its definitions and its
values. The work of a script is in main(), which runs only when the file is started. The test first makes sure of
that by reading the code, and it does not import a module that does more.

An import inside a function, or under the main guard, does not run when the module is imported. So every import
in the package is also looked up one by one: its module must be there, and for our own code the name in it.
"""

import ast
import importlib
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# The calls that may make a value at the top of a module. None of them opens, asks or writes anything.
MAKES_A_VALUE = {"Path", "Path(__file__).resolve", "date", "namedtuple", "pd.Timedelta", "pd.Timestamp", "re.compile"}


def modules():
    """Every Python file of aqi/ under the name it is imported by: aqi/tools/bench.py is aqi.tools.bench."""
    files = sorted(ROOT.glob("aqi/**/*.py"))
    return {".".join(path.relative_to(ROOT).with_suffix("").parts).removesuffix(".__init__"): path for path in files}


def calls_in(node):
    """The calls that run when this statement runs. What is inside a lambda runs later, if ever."""
    if isinstance(node, ast.Lambda):
        return
    if isinstance(node, ast.Call):
        yield ast.unparse(node.func)
    for child in ast.iter_child_nodes(node):
        yield from calls_in(child)


def more_than_defining(tree):
    """What the top of a module does besides importing, defining and setting values: [] for a module that is safe
    to import."""
    found = []
    for number, node in enumerate(tree.body):
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.ClassDef)):
            continue
        if number == 0 and isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            continue                                                    # the description of the file
        if isinstance(node, ast.If) and ast.unparse(node.test) == "__name__ == '__main__'":
            continue                                                    # runs only when the file is started
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            found.append(f"line {node.lineno}: {ast.unparse(node)[:80]}")
        found += [f"line {node.lineno}: a call of {call}" for call in calls_in(node) if call not in MAKES_A_VALUE]
    return found


def imports(tree):
    """(line, module, names) for every import in a file, at any depth: also inside a function."""
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0:
            yield node.lineno, node.module, [alias.name for alias in node.names]
        elif isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name, []


def has(module, name):
    """Would `from module import name` find it? As a name in the module, or as a file in the folder `module`."""
    if hasattr(importlib.import_module(module), name):
        return True
    try:
        return importlib.util.find_spec(f"{module}.{name}") is not None
    except ImportError:                                                 # `module` is a file, not a folder
        return False


def test_every_module_of_the_package_can_be_imported_and_every_import_in_it_finds_its_name():
    found = modules()
    assert len(found) > 30 and "aqi.paths" in found and "aqi.tools.apply_schema" in found
    trees = {name: ast.parse(path.read_text(encoding="utf-8")) for name, path in found.items()}

    # 1. By reading: a module that does more than import, define and set values is not imported here.
    does_more = {name: said for name, tree in trees.items() if (said := more_than_defining(tree))}
    assert does_more == {}

    # 2. Every module can be imported: the imports at its top find their files and their names.
    broken = {}
    for name in found:
        try:
            importlib.import_module(name)
        except Exception as problem:                                    # whatever it is, it is named with its module
            broken[name] = f"{type(problem).__name__}: {problem}"
    assert broken == {}

    # 3. Every import finds what it names: also one inside a function or under the main guard, which step 2
    #    does not run. A module of our own must have the name that is asked for. Any other module must exist,
    #    so a script that has moved is noticed when it is still imported by its old name.
    own = {path.stem for path in ROOT.glob("*.py")} | {"aqi"}
    lost = []
    for name, tree in trees.items():
        for line, module, names in imports(tree):
            first = module.split(".")[0]
            if first not in own:
                if importlib.util.find_spec(first) is None:
                    lost.append(f"{name}, line {line}: there is no module {first}")
                continue
            try:
                lost += [f"{name}, line {line}: {module} has no {wanted}" for wanted in names if not has(module, wanted)]
            except ImportError as problem:                              # the module itself is not there
                lost.append(f"{name}, line {line}: {problem}")
    assert lost == []
