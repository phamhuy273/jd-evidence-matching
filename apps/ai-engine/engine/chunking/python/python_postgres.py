"""Find PostgreSQL conflict-handled inserts and column types in SQLAlchemy code."""

import ast

from engine.chunking.python.python_jwt import scoped_calls


_INSERT = {"sqlalchemy.dialects.postgresql.insert"}
_JSONB = {"sqlalchemy.dialects.postgresql.JSONB", "sqlalchemy.dialects.postgresql.json.JSONB"}
_COLUMN = {"sqlalchemy.Column", "sqlalchemy.schema.Column", "sqlalchemy.sql.schema.Column",
           "sqlalchemy.orm.mapped_column"}


def _column_type(call):
    for kw in call.keywords:
        if kw.arg == "type_":
            return kw.value
    args = call.args
    if args and isinstance(args[0], ast.Constant) and isinstance(args[0].value, str):
        args = args[1:]  # Optional SQL column name can precede the type.
    return args[0] if args else None


def postgres_witnesses(tree):
    for scope, call in scoped_calls(tree):
        if isinstance(call.func, ast.Attribute) and call.func.attr == "on_conflict_do_nothing":
            base = call.func.value
            while (isinstance(base, ast.Call) and isinstance(base.func, ast.Attribute)
                   and base.func.attr == "values"):
                base = base.func.value
            if isinstance(base, ast.Call) and scope.resolves_to(base.func, _INSERT):
                yield ((base.lineno - 1, base.col_offset), (call.end_lineno - 1, call.end_col_offset),
                       ("postgresql", "role_postgresql_idempotent_insert"))
        elif scope.resolves_to(call.func, _COLUMN):
            datatype = _column_type(call)
            symbol = datatype.func if isinstance(datatype, ast.Call) else datatype
            if scope.resolves_to(symbol, _JSONB):
                yield ((call.lineno - 1, call.col_offset), (datatype.end_lineno - 1, datatype.end_col_offset),
                       ("postgresql", "role_postgresql_jsonb_mapping"))
