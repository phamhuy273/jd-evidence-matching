"""Citable Node.js API uses, TypeORM mappings and Prisma client operations."""

import json
import re

from engine.application.evidence.source_kind import is_test_path
from engine.chunking.typescript.nest_integrations import typeorm_driver_witness


_NODE_APIS = {
    "http": {"createServer", "request", "get"},
    "https": {"createServer", "request", "get"},
    "http2": {"createServer", "createSecureServer", "connect"},
    "net": {"createServer", "createConnection", "connect"},
    "tls": {"createServer", "connect"},
    "fs": {"readFile", "writeFile", "readFileSync", "writeFileSync", "createReadStream", "createWriteStream",
           "promises.readFile", "promises.writeFile"},
    "fs/promises": {"readFile", "writeFile", "open", "readdir"},
    "worker_threads": {"Worker"},
}
_NODE_SYMBOLS = {prefix + module + "." + interop + api
                 for module, apis in _NODE_APIS.items() for api in apis
                 for prefix in ("", "node:") for interop in ("", "default.")}
_MODULE_HINT = re.compile(r"""['"](?:node:[^'"]+|https?|http2|net|tls|fs(?:/promises)?|worker_threads|typeorm|nestjs-prisma|@prisma/(?:client|adapter-[\w-]+))['"]""")
_TOOL_FILE = re.compile(r"(?:^|/)(?:scripts?|tools?|fixtures|__mocks__|node_modules)/|"
                        r"(?:^|/)(?:build|gulpfile|gruntfile|[^/]+\.config)\.[cm]?[jt]sx?$", re.I)
_CLASS_MAPPINGS = {"typeorm.Entity", "typeorm.ChildEntity", "typeorm.ViewEntity"}
_FIELD_MAPPINGS = {"typeorm." + name for name in (
    "Column", "PrimaryColumn", "PrimaryGeneratedColumn", "CreateDateColumn", "UpdateDateColumn",
    "DeleteDateColumn", "VersionColumn", "OneToOne", "OneToMany", "ManyToOne", "ManyToMany",
    "JoinColumn", "JoinTable", "RelationId", "ViewColumn")}
_REPO_METHODS = {"find", "findBy", "findOne", "findOneBy", "findOneOrFail", "findOneByOrFail",
                 "findAndCount", "findAndCountBy", "save", "insert", "upsert", "update", "delete",
                 "remove", "count", "countBy", "exists", "existsBy", "createQueryBuilder", "softDelete"}
_ORM_CALLS = {"typeorm." + cls + "#instance." + method for cls in ("Repository", "EntityManager")
              for method in _REPO_METHODS} | {"typeorm.DataSource#instance." + name for name in (
                  "initialize", "destroy", "getRepository", "createQueryRunner", "transaction", "query")}
_PRISMA = "@prisma/client.PrismaClient"
_PRISMA_ADAPTERS = {
    "@prisma/adapter-better-sqlite3.PrismaBetterSqlite3": ("prisma",),
    "@prisma/adapter-libsql.PrismaLibSQL": ("prisma",),
    "@prisma/adapter-pg.PrismaPg": ("prisma", "postgresql"),
}
_MODEL_QUERY = {"findMany", "findFirst", "findFirstOrThrow", "findUnique", "findUniqueOrThrow", "create",
                "createMany", "createManyAndReturn", "update", "updateMany", "updateManyAndReturn", "upsert",
                "delete", "deleteMany", "count", "aggregate", "groupBy"}
_CLIENT_QUERY = {"$connect", "$disconnect", "$transaction", "$queryRaw", "$executeRaw"}


def has_runtime_orm_hint(content):
    return bool(_MODULE_HINT.search(content))


def _prisma_query(symbol):
    if not symbol:
        return None
    client, _, method = symbol.partition("#instance.")
    if client not in (_PRISMA, "nestjs-prisma.PrismaService"):
        return None
    if method in _CLIENT_QUERY:
        return method
    model, _, action = method.partition(".")
    return action if model.isidentifier() and action in _MODEL_QUERY else None


def _orm_operation(action):
    if action.startswith(("find", "count", "exists")) or action in ("aggregate", "groupBy"):
        return "read"
    if action.startswith(("createMany", "insert")) or action == "create":
        return "create"
    if action.startswith(("delete", "remove", "softDelete")):
        return "delete"
    if action.startswith("update"):
        return "update"
    # An upsert can insert or update, save can do either, and raw SQL needs further analysis.
    return "operation"


def _class_bases(root):
    for child in root.named_children:
        cls = child.child_by_field_name("declaration") if child.type == "export_statement" else child
        if cls is None or cls.type not in ("class_declaration", "abstract_class_declaration", "class"):
            continue
        heritage = next((c for c in cls.named_children if c.type == "class_heritage"), None)
        if heritage:
            for clause in heritage.named_children:
                base = clause.child_by_field_name("value") if clause.type == "extends_clause" else clause
                if base is not None:
                    yield base


def _mapping_decorator(call, symbol):
    dec = call.parent
    if dec is None or dec.type != "decorator":
        return False
    if symbol in _CLASS_MAPPINGS:
        return dec.parent.type in {"class", "class_declaration", "abstract_class_declaration", "export_statement"}
    if symbol in _FIELD_MAPPINGS:
        return dec.parent.type in {"public_field_definition", "field_definition"}
    return False


def runtime_orm_witnesses(path, root, bindings):
    if any(part.lower() in {"generated", "__generated__", "node_modules"} for part in path.split("/")):
        return
    node_runtime = not _TOOL_FILE.search(path) and not is_test_path(path)
    for statement in root.named_children:
        if statement.type == "comment":
            continue
        first = statement.named_children[0] if statement.named_children else None
        if statement.type != "expression_statement" or first is None or first.type != "string":
            break
        if first.text[1:-1] == b"use client":
            node_runtime = False
    for base in _class_bases(root):
        if bindings.resolve(base) == _PRISMA:
            yield base.start_point, base.end_point, ("prisma",)
    for expr in bindings.constructors:
        ctor = expr.child_by_field_name("constructor")
        symbol = bindings.resolve(ctor)
        if symbol == _PRISMA:
            yield expr.start_point, ctor.end_point, ("prisma", "role_prisma_connection")
        elif symbol in _PRISMA_ADAPTERS:
            yield expr.start_point, ctor.end_point, (*_PRISMA_ADAPTERS[symbol], "role_prisma_connection")
        elif symbol == "typeorm.DataSource":
            yield expr.start_point, ctor.end_point, ("typeorm", "role_typeorm_connection")
            args = expr.child_by_field_name("arguments")
            first = next((c for c in args.named_children if c.type != "comment"), None) if args else None
            yield from typeorm_driver_witness(expr.start_point, first)
        elif node_runtime and symbol in _NODE_SYMBOLS and symbol.endswith(".Worker"):
            yield expr.start_point, ctor.end_point, ("nodejs", "role_nodejs_operation")
    for call in bindings.calls:
        callee = call.child_by_field_name("function")
        args = call.child_by_field_name("arguments")
        if not callee or not args or not args.children:
            continue
        symbol = bindings.resolve(callee)
        start, end = callee.start_point, args.children[0].end_point
        if node_runtime and symbol in _NODE_SYMBOLS and not symbol.endswith(".Worker"):
            module, _, method = symbol.removeprefix("node:").replace(".default.", ".").partition(".")
            role = "operation"
            if module in ("http", "https", "http2"):
                role = "http_server" if method in ("createServer", "createSecureServer") else "http_client"
            yield start, end, ("nodejs", "role_nodejs_" + role)
        elif _mapping_decorator(call, symbol):
            yield start, end, ("typeorm", "role_typeorm_mapping")
        elif symbol in _ORM_CALLS:
            action = symbol.rsplit(".", 1)[-1]
            role = "connection" if action in ("initialize", "destroy", "getRepository", "createQueryRunner") else _orm_operation(action)
            yield start, end, ("typeorm", "role_typeorm_" + role)
        elif action := _prisma_query(symbol):
            role = "connection" if action in ("$connect", "$disconnect") else _orm_operation(action)
            yield start, end, ("prisma", "role_prisma_" + role)


_NODE_ENTRY = re.compile(r"(?:[\w@./-]+/)?(?:[\w.-]+\.(?:js|cjs|mjs)|main|server|index|app)$", re.I)


def _launches_node(argv):
    return (isinstance(argv, list) and len(argv) == 2 and argv[0] in ("node", "/usr/local/bin/node")
            and isinstance(argv[1], str) and _NODE_ENTRY.fullmatch(argv[1])
            and not _TOOL_FILE.search(argv[1]))


def node_docker_start_line(source):
    """Locate the effective launch instruction in the final stage, for a literal Node entry file."""
    commands = {}
    stage = False
    continuation = False
    for number, line in enumerate(source.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        # Heredoc payloads may contain unescaped Docker instructions.
        if "<<" in stripped:
            return None
        was_continuation = continuation
        continuation = stripped.endswith(("\\", "`"))
        if was_continuation:
            continue
        parts = stripped.split(None, 1)
        if len(parts) != 2:
            continue
        instruction, value = parts
        instruction = instruction.upper()
        if instruction == "FROM":
            stage = True
            commands.clear()
        elif stage and instruction in ("ENTRYPOINT", "CMD"):
            commands[instruction] = number, value if not continuation else ""
    entry = commands.get("ENTRYPOINT") or commands.get("CMD")
    if entry is None:
        return None
    number, raw = entry
    if raw.startswith("["):
        try:
            argv = json.loads(raw)
        except ValueError:
            return None
    else:
        argv = raw.split()
    if _launches_node(argv):
        return number
    return None


def _json_members(text, start, keys):
    """Locate the effective values of selected keys in a validated JSON object."""
    decoder = json.JSONDecoder()
    members = {}
    pos = start + 1
    while True:
        pos = re.compile(r"\s*").match(text, pos).end()
        if text[pos] == "}":
            return members
        key_start = pos
        key, pos = decoder.raw_decode(text, pos)
        value_start = re.compile(r"\s*:\s*").match(text, pos).end()
        _, end = decoder.raw_decode(text, value_start)
        if key in keys:
            members[key] = (key_start, value_start, end)
        pos = re.compile(r"\s*").match(text, end).end()
        if text[pos] == "}":
            return members
        pos += 1


def node_package_chunks(path, content):
    if _TOOL_FILE.search(path) or is_test_path(path):
        return
    try:
        manifest = json.loads(content)
    except (ValueError, RecursionError):
        return
    scripts = manifest.get("scripts") if isinstance(manifest, dict) else None
    if not isinstance(scripts, dict):
        return
    keys = {key for key in ("start", "start:prod", "start:production", "serve")
            if isinstance(scripts.get(key), str) and _launches_node(scripts[key].split())}
    if not keys:
        return
    _, obj, _ = _json_members(content, content.index("{"), {"scripts"})["scripts"]
    for first, _, end in _json_members(content, obj, keys).values():
        start_line = content.count("\n", 0, first) + 1
        end_line = start_line + content.count("\n", first, end)
        yield dict(file_path=path, start_line=start_line, end_line=end_line, class_name=None, method_name=None,
                   chunk_content=content[first:end], chunk_type="CONFIG_NODE_PACKAGE", framework_tags=["nodejs"],
                   context_header=f"// File: {path}\n// Lines: {start_line}-{end_line}")
