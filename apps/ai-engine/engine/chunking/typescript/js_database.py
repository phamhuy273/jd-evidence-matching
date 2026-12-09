"""Source witnesses for imported MySQL and Redis clients in JavaScript/TypeScript."""

JS_DATABASE_HINTS = ("redis", "mysql")

_MYSQL_PACKAGES = ("mysql", "mysql2", "mysql2/promise")
_REDIS_PACKAGES = ("redis", "@redis/client")
_MYSQL_FACTORIES = {f"{package}{access}.{name}" for package in _MYSQL_PACKAGES
                    for access in ("", ".default") for name in ("createConnection", "createPool")}
_REDIS_FACTORIES = {f"{package}{access}.{name}" for package in _REDIS_PACKAGES
                    for access in ("", ".default") for name in ("createClient", "createCluster")}
_REDIS_CTORS = {"ioredis", "ioredis.default", "ioredis.Redis", "ioredis.Cluster"}

# The shared resolver uses these exact factory signatures to follow a client
# through const assignments and await expressions to the operation that uses it.
_MYSQL_CLIENT = "mysql2.Connection#instance"
_REDIS_CLIENT = "redis.RedisClientType#instance"
JS_DB_CLIENT_FACTORIES = {
    **dict.fromkeys(_MYSQL_FACTORIES, _MYSQL_CLIENT),
    **dict.fromkeys(_REDIS_FACTORIES, _REDIS_CLIENT),
}
_MYSQL_RECEIVERS = {f"{package}.{name}#instance" for package in _MYSQL_PACKAGES
                    for name in ("Pool", "Connection", "PoolConnection")}
_REDIS_RECEIVERS = {ctor + "#instance" for ctor in _REDIS_CTORS} | {
    f"{package}.{name}#instance" for package in _REDIS_PACKAGES
    for name in ("RedisClientType", "RedisClusterType")}
_MYSQL_CALLS = {receiver + "." + name for receiver in _MYSQL_RECEIVERS
                for name in ("execute", "query", "getConnection", "connect", "beginTransaction")}
_REDIS_CALLS = {receiver + "." + name for receiver in _REDIS_RECEIVERS for name in (
    "connect", "get", "set", "del", "expire", "ttl", "mGet", "mget", "hGet", "hget", "hSet", "hset",
    "sAdd", "sadd", "lPush", "lpush", "rPush", "rpush", "publish", "subscribe", "incr", "incrBy", "incrby",
    "setEx", "setex", "pSetEx", "psetex", "multi", "pipeline", "sendCommand", "ping",
)}


def js_database_witnesses(_root, bindings):
    for call in bindings.calls:
        func = call.child_by_field_name("function")
        args = call.child_by_field_name("arguments")
        if func is None or args is None or args.type != "arguments":
            continue
        symbol = bindings.resolve(func)
        if symbol in _MYSQL_FACTORIES or symbol in _MYSQL_CALLS:
            operation = symbol.rsplit(".", 1)[-1]
            role = "operation" if operation in ("execute", "query", "beginTransaction") else "connection"
            yield func.start_point, args.children[0].end_point, ("mysql", "role_mysql_" + role)
        elif symbol in _REDIS_FACTORIES or symbol in _REDIS_CALLS:
            operation = symbol.rsplit(".", 1)[-1]
            role = operation if operation in ("publish", "subscribe") else "operation"
            if symbol in _REDIS_FACTORIES or operation in ("connect", "ping"):
                role = "connection"
            yield func.start_point, args.children[0].end_point, ("redis", "role_redis_" + role)
    for node in bindings.constructors:
        ctor = node.child_by_field_name("constructor")
        if ctor is not None and bindings.resolve(ctor) in _REDIS_CTORS:
            yield node.start_point, ctor.end_point, ("redis", "role_redis_connection")
