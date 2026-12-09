"""Direct, citable uses of Nest HTTP client, TypeORM, Config and Passport integrations."""

from engine.chunking.typescript.nest_behavior import production_path

_HTTP_SERVICE = "@nestjs/axios.HttpService#instance."
_HTTP_VERBS = {"get", "post", "put", "patch", "delete", "head", "options", "request"}
_HTTP_CLIENT_CALLS = {_HTTP_SERVICE + prefix + method
                      for prefix in ("", "axiosRef.") for method in _HTTP_VERBS}
_ORM = "@nestjs/typeorm.TypeOrmModule."
_CONFIG = "@nestjs/config.ConfigModule."
_PASSPORT = {"@nestjs/passport.AuthGuard", "@nestjs/passport.PassportStrategy"}
_NESTED_SCOPES = {
    "arrow_function", "function_expression", "function_declaration",
    "generator_function", "generator_function_declaration", "method_definition",
    "class", "class_declaration", "abstract_class_declaration",
}


def _child(node):
    return next((child for child in node.named_children if child.type != "comment"), None)


def _expression(node):
    while node is not None and node.type in ("parenthesized_expression", "as_expression", "satisfies_expression"):
        node = _child(node)
    return node


def _property_value(obj, name):
    """A later spread or computed key could overwrite an earlier literal."""
    if obj is None or obj.type != "object":
        return None
    for entry in reversed(obj.named_children):
        if entry.type == "comment":
            continue
        if entry.type == "spread_element":
            return None
        key = entry.child_by_field_name("key") or entry.child_by_field_name("name") or entry
        if key.type == "computed_property_name":
            return None
        key_text = key.text[1:-1] if key.type == "string" else key.text
        if key_text == name:
            if entry.type == "method_definition":
                return entry
            return _expression(entry.child_by_field_name("value"))
    return None


def _single_top_level_return(block):
    """Return the unique return_statement of block when it is unconditional and top-level."""
    returns = []
    stack = list(block.named_children)
    while stack:
        node = stack.pop()
        if node.type in _NESTED_SCOPES:
            continue
        if node.type == "return_statement":
            returns.append(node)
            if len(returns) > 1:
                return None
            continue
        stack.extend(node.named_children)
    if len(returns) != 1 or returns[0].parent != block:
        return None
    return returns[0]


def _literal_factory_options(factory):
    if factory is None or factory.type not in ("arrow_function", "function_expression", "method_definition"):
        return None
    body = _expression(factory.child_by_field_name("body"))
    if body is not None and body.type == "statement_block":
        ret = _single_top_level_return(body)
        if ret is None:
            return None
        return _expression(_child(ret))
    return body


def typeorm_driver_witness(start, options):
    driver = _property_value(_expression(options), b"type")
    if driver is not None and driver.type == "string":
        tag = {b"postgres": "postgresql", b"mysql": "mysql"}.get(driver.text[1:-1])
        if tag:
            yield start, driver.end_point, (tag, "role_" + tag + "_connection")


def nest_integration_witnesses(_root, bindings, path=None):
    """Yield exact (start point, end point, tags) for the shared TypeScript AST."""
    application = production_path(path) if path is not None else True
    for call in bindings.calls:
        function = call.child_by_field_name("function")
        arguments = call.child_by_field_name("arguments")
        if function is None or arguments is None:
            continue
        prop = function.child_by_field_name("property")
        if prop is None:
            symbol = bindings.resolve(function)
            if symbol in _PASSPORT:
                yield function.start_point, arguments.children[0].end_point, ("nestjs",)
            continue
        method = prop.text.decode("utf-8")
        if method not in _HTTP_VERBS and method not in ("forRoot", "forRootAsync", "forFeature", "AuthGuard", "PassportStrategy"):
            continue
        first_arg = _child(arguments)
        symbol = bindings.resolve(function)
        if symbol in _PASSPORT:
            yield function.start_point, arguments.children[0].end_point, ("nestjs",)
        elif symbol in (_CONFIG + "forRoot", _CONFIG + "forFeature"):
            tags = ("nestjs", "role_nest_configuration") if application else ("nestjs",)
            yield function.start_point, arguments.children[0].end_point, tags
        elif symbol in _HTTP_CLIENT_CALLS and first_arg is not None:
            yield function.start_point, arguments.children[0].end_point, ("nestjs", "rest_client", "role_http_client")
        elif symbol in (_ORM + "forRoot", _ORM + "forRootAsync", _ORM + "forFeature"):
            yield function.start_point, arguments.children[0].end_point, ("nestjs", "typeorm", "role_typeorm_configuration")
            if symbol == _ORM + "forFeature":
                continue
            options = _expression(first_arg)
            if symbol == _ORM + "forRootAsync":
                options = _literal_factory_options(_property_value(options, b"useFactory"))
            yield from typeorm_driver_witness(function.start_point, options)
