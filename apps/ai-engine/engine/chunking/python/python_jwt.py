"""Identify calls to imported JWT functions in the lexical scope of the source file."""

import ast
from bisect import bisect_left
from collections import defaultdict


JWT_METHODS = {module + "." + method for module in ("jwt", "jose.jwt", "authlib.jose.jwt")
               for method in ("encode", "decode")}


class _Scope(ast.NodeVisitor):
    def __init__(self, parent=None, *, class_body=False, comprehension=False):
        self.parent = parent
        self.class_body = class_body
        self.comprehension = comprehension
        self.bindings = defaultdict(set)
        self.declarations = {}
        self.calls = []
        self.children = []

    def _child(self, *, class_body=False, comprehension=False):
        # A method resolves free names outside its class dictionary.
        child = _Scope(self.parent if self.class_body else self, class_body=class_body, comprehension=comprehension)
        self.children.append(child)
        return child

    def visit_Import(self, node):
        for item in node.names:
            local = item.asname or item.name.split(".")[0]
            self.bindings[local].add((item.name if item.asname else local, node.lineno))

    def visit_ImportFrom(self, node):
        for item in node.names:
            local = item.asname or item.name
            module = "." * node.level + (node.module or "")
            self.bindings[local].add((module + "." + item.name, node.lineno))

    def visit_Name(self, node):
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.bindings[node.id].add(None)

    def visit_NamedExpr(self, node):
        outer = self
        while outer.comprehension:
            outer = outer.parent
        outer.visit(node.target)
        self.visit(node.value)

    def visit_ExceptHandler(self, node):
        if node.name:
            self.bindings[node.name].add(None)
        self.generic_visit(node)

    def visit_MatchAs(self, node):
        if node.name:
            self.bindings[node.name].add(None)
        self.generic_visit(node)

    visit_MatchStar = visit_MatchAs

    def visit_MatchMapping(self, node):
        if node.rest:
            self.bindings[node.rest].add(None)
        self.generic_visit(node)

    def visit_Global(self, node):
        self.declarations.update(dict.fromkeys(node.names, "global"))

    def visit_Nonlocal(self, node):
        self.declarations.update(dict.fromkeys(node.names, "nonlocal"))

    def visit_Call(self, node):
        self.calls.append(node)
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        self.bindings[node.name].add(None)
        for expr in node.decorator_list:
            self.visit(expr)
        self._function(node.args, node.body)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node):
        self._function(node.args, [node.body])

    def _function(self, args, body):
        for default in [*args.defaults, *args.kw_defaults]:
            if default is not None:
                self.visit(default)
        child = self._child()
        for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg]:
            if arg is not None:
                child.bindings[arg.arg].add(None)
        for node in body:
            child.visit(node)

    def visit_ClassDef(self, node):
        self.bindings[node.name].add(None)
        for expr in [*node.decorator_list, *node.bases, *node.keywords]:
            self.visit(expr)
        child = self._child(class_body=True)
        for stmt in node.body:
            child.visit(stmt)

    def visit_ListComp(self, node):
        child = self._child(comprehension=True)
        for index, gen in enumerate(node.generators):
            (child if index else self).visit(gen.iter)
            child.visit(gen.target)
            for condition in gen.ifs:
                child.visit(condition)
        for expr in ([node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]):
            child.visit(expr)

    visit_GeneratorExp = visit_SetComp = visit_DictComp = visit_ListComp

    def scopes(self):
        yield self
        for child in self.children:
            yield from child.scopes()

    def mark_external_writes(self):
        for name, kind in self.declarations.items():
            if name not in self.bindings:
                continue
            outer = self.parent
            while outer and outer.parent and (kind == "global" or name not in outer.bindings):
                outer = outer.parent
            if outer:
                outer.bindings[name].add(None)

    def resolves_to(self, func, targets):
        attrs = []
        expr = func
        while isinstance(expr, ast.Attribute):
            attrs.append(expr.attr)
            expr = expr.value
        if not isinstance(expr, ast.Name):
            return False
        scope = self
        while scope:
            # A wildcard import could replace this name with an unrelated callable.
            if "*" in scope.bindings:
                return False
            if expr.id in scope.bindings:
                candidates = scope.bindings[expr.id]
                if None in candidates or len({path for path, _ in candidates}) != 1:
                    return False
                path = next(iter(candidates))[0]
                if scope is self and min(line for _, line in candidates) > func.lineno:
                    return False
                return ".".join([path, *reversed(attrs)]) in targets
            if scope.parent and scope.declarations.get(expr.id) == "global":
                while scope.parent:
                    scope = scope.parent
            else:
                scope = scope.parent
        return False


def scoped_calls(tree):
    """Yield each call alongside its resolved lexical bindings."""
    root = _Scope()
    try:
        root.visit(tree)
    except RecursionError:
        # Keep indexing the file when a deeply nested AST cannot be analysed safely.
        return
    scopes = list(root.scopes())
    for scope in scopes:
        scope.mark_external_writes()
    for scope in scopes:
        for call in scope.calls:
            yield scope, call


def jwt_callees(tree):
    return sorted((call.func.lineno, call.func.col_offset, call.func.end_lineno, call.func.end_col_offset)
                  for scope, call in scoped_calls(tree) if scope.resolves_to(call.func, JWT_METHODS))


def chunk_uses_jwt(callees, chunk):
    first = (chunk["start_line"], chunk["start_column"])
    end = (chunk["end_line"], chunk["end_column"])
    index = bisect_left(callees, first)
    while index < len(callees):
        line, column, last_line, last_column = callees[index]
        if (line, column) >= end:
            break
        if (last_line, last_column) <= end:
            return True
        index += 1
    return False
