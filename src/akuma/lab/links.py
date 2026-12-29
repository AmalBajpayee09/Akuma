"""Bounded, static Python call paths. Never import the project."""

import ast
from collections import defaultdict, deque
from itertools import islice

from akuma.lab import poly


def bindings(tree, module):
    """Keep simple unambiguous top-level definitions and imports."""
    names = defaultdict(list)
    for item in tree.body:
        if isinstance(item, ast.FunctionDef):
            names[item.name].append(module + "." + item.name)
        elif isinstance(item, ast.Import):
            for alias in item.names:
                if alias.asname or "." not in alias.name:
                    names[alias.asname or alias.name].append(alias.name)
        elif isinstance(item, ast.ImportFrom):
            if item.level >= len(module.split(".")) and item.level:
                continue
            parts = module.split(".")[: -item.level] if item.level else []
            if item.module:
                parts.append(item.module)
            for alias in item.names:
                names[alias.asname or alias.name].append(".".join([*parts, alias.name]))
        elif isinstance(
            item, (ast.Assign, ast.AnnAssign, ast.ClassDef, ast.AsyncFunctionDef)
        ):
            if isinstance(item, (ast.ClassDef, ast.AsyncFunctionDef)):
                names[item.name].append(None)
            else:
                for node in ast.walk(item):
                    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                        names[node.id].append(None)
    return {k: v[0] for k, v in names.items() if len(v) == 1 and v[0]}


def body_nodes(fn):
    pending = deque(fn.body)
    while pending:
        node = pending.popleft()
        if isinstance(
            node,
            (
                ast.FunctionDef,
                ast.AsyncFunctionDef,
                ast.ClassDef,
                ast.Lambda,
                ast.ListComp,
                ast.DictComp,
                ast.SetComp,
                ast.GeneratorExp,
            ),
        ):
            continue
        yield node
        pending.extend(ast.iter_child_nodes(node))


def callees(tree, module, fn):
    names = bindings(tree, module)
    for node in ast.walk(fn):
        if isinstance(node, ast.arg):
            names.pop(node.arg, None)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            names.pop(node.id, None)
        elif isinstance(node, ast.alias):
            names.pop(node.asname or node.name.split(".")[0], None)
        elif (
            isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))
            and node is not fn
        ):
            names.pop(node.name, None)
    for node in body_nodes(fn):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        if isinstance(f, ast.Name) and f.id in names:
            yield names[f.id]
        elif (
            isinstance(f, ast.Attribute)
            and isinstance(f.value, ast.Name)
            and f.value.id in names
        ):
            yield names[f.value.id] + "." + f.attr


def paths(files, target):
    queue = deque([(target,)])
    seen = set()
    while queue and len(seen) < 12:
        chain = queue.popleft()
        current = chain[-1]
        if current in seen or "." not in current:
            continue
        seen.add(current)
        module, name = current.rsplit(".", 1)
        path = module.replace(".", "/") + ".py"
        if path not in files or poly.locked(path):
            continue
        try:
            tree = ast.parse(files[path].decode())
        except (SyntaxError, ValueError, RecursionError):
            continue
        functions = [
            f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name == name
        ]
        if len(functions) != 1 or bindings(tree, module).get(name) != current:
            continue
        fn = functions[0]
        yield path, fn, chain
        if len(chain) < 4:
            for child in dict.fromkeys(islice(callees(tree, module, fn), 32)):
                if child not in seen:
                    queue.append((*chain, child))


def choices(files, target, proposals):
    """Prioritize the first candidate from each file before alternatives."""
    selected = []
    extras = []
    used = set()
    for path, fn, chain in paths(files, target):
        for patch, line in islice(proposals(files, path, fn), 4):
            info = {"path": path, "line": line, "chain": list(chain)}
            if path in used:
                extras.append((patch, info))
            else:
                selected.append((patch, info))
                used.add(path)
        if len(selected) == 4:
            break
    return (selected + extras)[:4]
