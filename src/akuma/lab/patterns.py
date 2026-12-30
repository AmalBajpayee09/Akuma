"""Name-independent hints for one Python return expression and direct wrappers."""

import ast
import json

from akuma.core.models import digest
from akuma.lab import context, links


def rename(expression, old, new):
    tree = ast.parse(expression, mode="eval")
    names = dict(zip(old, new, strict=True))
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            node.id = names[node.id]
    return ast.unparse(tree.body)


def identify(files, rule, scope, repository, image):
    """Only accept a straight chain of argument-preserving wrappers."""
    if len(scope) != 1:
        return None
    function, (_, value, args, chain) = next(iter(scope.items()))
    if not args or len(args) != len(set(args)):
        return None
    slots = [f"arg{i}" for i in range(len(args))]
    visited = []
    for _, fn, path in links.paths(files, rule.target):
        body = fn.body
        if ast.get_docstring(fn) is not None:
            body = body[1:]
        params = fn.args
        names = [p.arg for p in params.posonlyargs + params.args]
        if (
            list(path) != chain[: len(visited) + 1]
            or len(body) != 1
            or not isinstance(body[0], ast.Return)
            or len(names) != len(args)
            or fn.decorator_list
            or params.defaults
            or params.kwonlyargs
            or params.vararg
            or params.kwarg
        ):
            return None
        visited.append(path[-1])
        if path[-1] != function:
            call = body[0].value
            if not (
                isinstance(call, ast.Call)
                and not call.keywords
                and all(isinstance(a, ast.Name) for a in call.args)
                and [a.id for a in call.args] == names
            ):
                return None
    if visited != chain or not isinstance(
        value, (ast.BinOp, ast.Compare, ast.BoolOp, ast.UnaryOp)
    ):
        return None
    if any(
        not isinstance(
            node,
            (
                ast.Name,
                ast.Load,
                ast.Constant,
                ast.BinOp,
                ast.Compare,
                ast.BoolOp,
                ast.UnaryOp,
                ast.operator,
                ast.boolop,
                ast.unaryop,
                ast.cmpop,
            ),
        )
        for node in ast.walk(value)
    ):
        return None
    try:
        normalized = rename(ast.unparse(value), args, slots)
    except KeyError:
        return None
    signature = [
        "python-return-v1",
        repository,
        image,
        rule.model_dump(exclude={"target"}),
        len(chain),
        len(args),
        normalized,
    ]
    return digest(json.dumps(signature, sort_keys=True).encode()), function, args, slots


def adapt(files, scope, pattern, template):
    _, function, args, slots = pattern
    expression = rename(template, slots, args)
    return context.patch(
        files, scope, context.Edit(function=function, expression=expression)
    )
