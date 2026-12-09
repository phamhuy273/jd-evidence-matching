"""Bound JWT operations, with the exact span of the callee through its opening parenthesis."""

from engine.chunking.typescript.ts_bindings import TypescriptBindings


_OPERATIONS = {
    **{"@nestjs/jwt.JwtService#instance." + method: ("jwt", "nestjs", "jwt_" + action, "nest_jwt_" + action)
       for method, action in (("sign", "sign"), ("signAsync", "sign"), ("verify", "verify"),
                              ("verifyAsync", "verify"), ("decode", "decode"))},
    **{"@nestjs/jwt.JwtModule." + method: ("jwt", "nestjs", "jwt_config", "nest_jwt_config")
       for method in ("register", "registerAsync")},
    **{"jsonwebtoken." + method: ("jwt", "jwt_" + method) for method in ("sign", "verify", "decode")},
    "jose.jwtVerify": ("jwt", "jwt_verify"),
    "jose.decodeJwt": ("jwt", "jwt_decode"),
    "jose.SignJWT#instance.sign": ("jwt", "jwt_sign"),
}


def javascript_jwt_evidence(root, bindings=None):
    bindings = bindings or TypescriptBindings(root)
    evidence = []
    for call in bindings.calls:
        callee = call.child_by_field_name("function")
        args = call.child_by_field_name("arguments")
        if not callee or not args or args.type != "arguments":
            continue
        symbol = bindings.resolve(callee)
        if (symbol == "@nestjs/passport.PassportStrategy" and call.parent is not None
                and call.parent.type in {"extends_clause", "class_heritage"}):
            strategy = next((child for child in args.named_children if child.type != "comment"), None)
            if strategy is not None and bindings.resolve(strategy) == "passport-jwt.Strategy":
                evidence.append((tuple(callee.start_point), tuple(strategy.end_point),
                                 ("jwt", "nestjs", "jwt_config", "nest_jwt_config")))
            continue
        tags = _OPERATIONS.get(symbol)
        if tags:
            row, column = args.start_point
            evidence.append((tuple(callee.start_point), (row, column + 1), tags))
    for node in bindings.constructors:
        constructor = node.child_by_field_name("constructor")
        if bindings.resolve(constructor) == "jose.SignJWT":
            evidence.append((tuple(node.start_point), tuple(constructor.end_point), ("jwt",)))
    return evidence


def file_jwt_evidence(path, source):
    """For standalone snippet callers that do not carry the already-parsed enterprise tree."""
    if not any(pkg in source for pkg in ("jwt", "jose")):
        return []
    extension = path.lower().rsplit(".", 1)[-1]
    if extension not in ("ts", "tsx", "js", "jsx"):
        return []
    # Avoid a module cycle: the enterprise parser also uses javascript_jwt_evidence.
    from engine.chunking.core.tree_sitter_loader import ast_loader
    parser = ast_loader.parsers.get({"ts": "typescript", "tsx": "tsx", "js": "javascript", "jsx": "javascript"}[extension])
    return javascript_jwt_evidence(parser.parse(source.encode()).root_node) if parser else []
