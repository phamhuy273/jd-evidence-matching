"""Locate concrete JDBC/MySQL and Redis operations in a Java syntax tree."""

from collections import defaultdict


JAVA_DATABASE_HINTS = ("mysql", "redis", "jedis")
_SPRING = "org.springframework.data.redis.core."
_TEMPLATES = {_SPRING + name for name in ("RedisTemplate", "StringRedisTemplate", "RedisOperations",
                                           "ReactiveRedisTemplate", "ReactiveStringRedisTemplate")}
_VIEWS = {_SPRING + name for name in ("ValueOperations", "HashOperations", "SetOperations", "ListOperations",
                                       "ZSetOperations", "ReactiveValueOperations", "ReactiveHashOperations")}
_VIEW_METHODS = {"opsForValue", "opsForHash", "opsForSet", "opsForList", "opsForZSet"}
_JEDIS = {"redis.clients.jedis." + name for name in ("Jedis", "JedisPooled", "UnifiedJedis", "JedisCluster")}
_POOL = "redis.clients.jedis.JedisPool"
_LETTUCE = "io.lettuce.core.RedisClient"
_CONNECTION = "io.lettuce.core.api.StatefulRedisConnection"
_COMMANDS = {"io.lettuce.core.api." + name for name in
             ("sync.RedisCommands", "async.RedisAsyncCommands", "reactive.RedisReactiveCommands")}
_MYSQL_SOURCES = {"com.mysql.cj.jdbc." + name for name in ("MysqlDataSource", "MysqlConnectionPoolDataSource")}
_DRIVER_MANAGER = "java.sql.DriverManager"
_TYPES = _TEMPLATES | _VIEWS | _JEDIS | _COMMANDS | _MYSQL_SOURCES | {_POOL, _LETTUCE, _CONNECTION, _DRIVER_MANAGER}
_VALUE_ACTIONS = {"get", "set", "delete", "del", "put", "getAndSet", "increment", "incr", "decrement", "decr",
                  "getAndDelete", "setIfAbsent", "multiGet", "multiSet", "add", "remove", "leftPush", "rightPop",
                  "expire", "exists", "sadd", "lpush", "hget", "hset", "setex", "publish", "subscribe", "ping"}
_CLASSES = {"class_body", "enum_body", "interface_body", "record_body"}
_SCOPES = _CLASSES | {"program", "block", "method_declaration", "constructor_declaration", "lambda_expression",
                      "catch_clause", "enhanced_for_statement", "for_statement", "try_with_resources_statement"}


def _text(node):
    return node.text.decode("utf-8") if node is not None else ""


def _up(node):
    while node is not None:
        yield node
        node = node.parent


def java_database_witnesses(root):
    """A method named get/set alone cannot establish which database is used."""
    imports = set()
    for item in root.named_children:
        if item.type == "import_declaration":
            imports.add(_text(item).removeprefix("import").removesuffix(";").strip())
    declared = set()
    variables = defaultdict(dict)
    calls, constructors = [], []
    pending = [(root, root)]
    while pending:
        node, scope = pending.pop()
        kind = node.type
        if kind in _SCOPES:
            scope = node
        if kind in {"class_declaration", "record_declaration", "enum_declaration", "interface_declaration"}:
            declared.add(_text(node.child_by_field_name("name")))
        elif kind in {"variable_declarator", "formal_parameter", "catch_formal_parameter", "enhanced_for_statement",
                      "resource"}:
            owner = node.parent if kind == "variable_declarator" else node
            name = _text(node.child_by_field_name("name"))
            hint = owner.child_by_field_name("type")
            if hint is not None and hint.type == "generic_type":
                hint = hint.named_children[0]
            if name:
                variables[scope][name] = _text(hint)
        elif kind == "lambda_expression":
            params = node.child_by_field_name("parameters")
            if params is not None:
                for ident in ([params] if params.type == "identifier" else params.named_children):
                    if ident.type == "identifier":
                        variables[scope][_text(ident)] = ""
        elif kind == "method_invocation":
            calls.append(node)
        elif kind == "object_creation_expression":
            constructors.append(node)
        pending.extend((child, scope) for child in node.named_children)

    simple_imports = {name.rsplit(".", 1)[-1]: name for name in imports if not name.endswith(".*")}
    wildcard_packages = {name[:-2] for name in imports if name.endswith(".*")}

    def class_type(name):
        if name in _TYPES:
            return name
        if not name or "." in name or name in declared:
            return None
        candidate = simple_imports.get(name)
        if candidate is None and len(wildcard_packages) == 1:
            candidate = next(iter(wildcard_packages)) + "." + name
        return candidate if candidate in _TYPES else None

    def object_type(node, depth=0):
        if node is None or depth > 12:
            return None
        kind = node.type
        if kind == "object_creation_expression":
            return class_type(_text(node.child_by_field_name("type")))
        if kind == "method_invocation":
            owner, method = invocation(node, depth + 1)
            if owner in _TEMPLATES and method in _VIEW_METHODS:
                return _SPRING + "ValueOperations"  # Common operation marker for derived views.
            if owner == _POOL and method == "getResource":
                return "redis.clients.jedis.Jedis"
            if owner == _LETTUCE and method == "connect":
                return _CONNECTION
            if owner == _CONNECTION and method in {"sync", "async", "reactive"}:
                return "io.lettuce.core.api.sync.RedisCommands"
            return None
        if kind == "field_access" and _text(node.child_by_field_name("object")) == "this":
            body = next((p for p in _up(node) if p.type in _CLASSES), None)
            return class_type(variables[body].get(_text(node.child_by_field_name("field")), ""))
        name = _text(node)
        if kind == "identifier":
            for owner in _up(node):
                if name in variables.get(owner, {}):
                    return class_type(variables[owner][name])
        return class_type(name)

    def invocation(node, depth=0):
        return object_type(node.child_by_field_name("object"), depth), _text(node.child_by_field_name("name"))

    for ctor in constructors:
        node = ctor.child_by_field_name("type")
        symbol = class_type(_text(node))
        if symbol in _MYSQL_SOURCES:
            yield ctor.start_point, node.end_point, ("mysql", "role_mysql_connection")
        elif symbol in _JEDIS or symbol == _POOL:
            yield ctor.start_point, node.end_point, ("redis", "role_redis_connection")
    for call in calls:
        args = call.child_by_field_name("arguments")
        if args is None or not args.children:
            continue
        owner, method = invocation(call)
        if owner == _DRIVER_MANAGER and method == "getConnection":
            arg = next((arg for arg in args.named_children if arg.type != "comment"), None)
            if arg is not None and arg.type == "string_literal" and arg.text.lower().startswith(b'"jdbc:mysql:'):
                yield call.start_point, arg.end_point, ("mysql", "role_mysql_connection")
        elif owner in _MYSQL_SOURCES and method in {"getConnection", "setURL", "setUrl", "setServerName"}:
            yield call.start_point, args.children[0].end_point, ("mysql", "role_mysql_connection")
        elif (owner in _VIEWS | _JEDIS | _COMMANDS and method in _VALUE_ACTIONS
              or owner in _TEMPLATES and method in {"delete", "expire", "hasKey", "convertAndSend", "execute"}
              or owner == _POOL and method == "getResource"
              or owner == _LETTUCE and method in {"create", "connect"}):
            role = {"convertAndSend": "publish", "publish": "publish", "subscribe": "subscribe",
                    "getResource": "connection", "create": "connection", "connect": "connection"}.get(method, "operation")
            yield call.start_point, args.children[0].end_point, ("redis", "role_redis_" + role)
