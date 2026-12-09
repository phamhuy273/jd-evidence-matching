"""Locate implemented HTTP handlers on locally constructed FastAPI/Flask routers."""

import ast


_ROUTERS = {"fastapi.FastAPI", "fastapi.APIRouter", "flask.Flask", "flask.Blueprint"}
_VERBS = {"get", "post", "put", "patch", "delete", "api_route", "route"}


def _symbol(node, names):
    if isinstance(node, ast.Name):
        return names.get(node.id)
    if isinstance(node, ast.Attribute):
        parent = _symbol(node.value, names)
        if parent:
            return parent + "." + node.attr
    return None


def _executes(body):
    stack = list(body)
    while stack:
        stmt = stack.pop()
        if isinstance(stmt, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.Raise)):
            continue
        if isinstance(stmt, ast.Call):
            receiver = stmt.func.value if isinstance(stmt.func, ast.Attribute) else None
            if isinstance(receiver, ast.Name) and receiver.id in {"log", "logger", "logging"}:
                continue
            if isinstance(stmt.func, ast.Name) and stmt.func.id == "print":
                continue
            return True
        if isinstance(stmt, (ast.Yield, ast.YieldFrom, ast.Await)):
            return True
        if isinstance(stmt, ast.Return) and isinstance(stmt.value, (ast.BinOp, ast.Subscript, ast.Attribute)):
            return True
        stack.extend(ast.iter_child_nodes(stmt))
    return False


def python_http_handlers(tree):
    names = {}
    routers = set()
    for stmt in tree.body:
        if isinstance(stmt, (ast.ImportFrom, ast.Import)):
            for alias in stmt.names:
                local = alias.asname or alias.name.split(".")[0]
                if isinstance(stmt, ast.ImportFrom):
                    names[local] = "." * stmt.level + (stmt.module or "") + "." + alias.name
                else:
                    names[local] = alias.name if alias.asname else local
                routers.discard(local)
        elif isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
            verified = isinstance(stmt.value, ast.Call) and _symbol(stmt.value.func, names) in _ROUTERS
            for target in targets:
                if isinstance(target, ast.Name):
                    names.pop(target.id, None)
                    routers.discard(target.id)
                    if verified:
                        routers.add(target.id)
        elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if not isinstance(stmt, ast.ClassDef):
                for decorator in stmt.decorator_list:
                    func = decorator.func if isinstance(decorator, ast.Call) else None
                    if (isinstance(func, ast.Attribute) and func.attr in _VERBS
                            and isinstance(func.value, ast.Name) and func.value.id in routers and _executes(stmt.body)):
                        yield (decorator.lineno - 1, decorator.col_offset - 1), (stmt.end_lineno - 1, stmt.end_col_offset), (
                            "impl_http_handler",)
                        break
            names.pop(stmt.name, None)
            routers.discard(stmt.name)
