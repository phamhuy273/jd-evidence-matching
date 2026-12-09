"""Provenance-checked NestJS declarations and HTTP route handlers."""

from engine.chunking.typescript.nest_behavior import module_has_config, nest_method_behavior, pipeline_methods, production_path

_COMMON = "@nestjs/common."
_HTTP = {_COMMON + name for name in (
    "Get", "Post", "Put", "Patch", "Delete", "Head", "Options", "All", "Search", "QueryMethod", "RequestMapping",
    "Propfind", "Proppatch", "Mkcol", "Copy", "Move", "Lock", "Unlock",
)}
_PIPELINE_DECORATORS = {_COMMON + name for name in ("UseGuards", "UsePipes", "UseInterceptors", "UseFilters")}
_CLASS_DECORATORS = _PIPELINE_DECORATORS | {_COMMON + name for name in (
    "Controller", "Injectable", "Module", "Global", "Catch",
)} | {"@nestjs/websockets.WebSocketGateway", "@nestjs/graphql.Resolver"}
_NON_HTTP_HANDLERS = {
    _COMMON + "Sse",
    "@nestjs/microservices.MessagePattern", "@nestjs/microservices.EventPattern",
    "@nestjs/websockets.SubscribeMessage",
    "@nestjs/graphql.Query", "@nestjs/graphql.Mutation",
    "@nestjs/graphql.Subscription", "@nestjs/graphql.ResolveField",
    "@nestjs/schedule.Cron", "@nestjs/schedule.Interval", "@nestjs/schedule.Timeout",
}
_METHOD_DECORATORS = _PIPELINE_DECORATORS | _NON_HTTP_HANDLERS
_FACTORIES = {"@nestjs/core.NestFactory." + name for name in (
    "create", "createApplicationContext", "createMicroservice",
)}


def decorators(node):
    """Decorators may be inside the node (JS), before it (TS), or on an export."""
    before = []
    sibling = node.prev_named_sibling
    while sibling and sibling.type in ("decorator", "comment"):
        if sibling.type == "decorator":
            before.append(sibling)
        sibling = sibling.prev_named_sibling
    before.reverse()
    if node.parent and node.parent.type == "export_statement":
        before.extend(child for child in node.parent.named_children if child.type == "decorator")
    return before + [child for child in node.named_children if child.type == "decorator"]


def _decorator_import(node, bindings):
    if node.has_error or not node.named_children:
        return None
    call = node.named_children[0]
    if call.type == "call_expression":
        return bindings.resolve(call.child_by_field_name("function"))
    return None


def framework_witnesses(root, bindings, path=None):
    # Inspect class and method decorators in their syntactic roles. The HTTP
    # witness must cover the decorator, signature and the start of the body.
    application = production_path(path) if path is not None else True
    for statement in root.named_children:
        cls = statement.child_by_field_name("declaration") if statement.type == "export_statement" else statement
        if cls is None or cls.type not in ("class_declaration", "abstract_class_declaration", "class"):
            continue
        body = cls.child_by_field_name("body")
        if body is None:
            continue
        class_symbols = set()
        for dec in decorators(cls):
            symbol = _decorator_import(dec, bindings)
            if symbol in _CLASS_DECORATORS:
                class_symbols.add(symbol)
                if application and symbol == _COMMON + "Module" and module_has_config(dec):
                    yield dec.start_point, dec.end_point, ("nestjs", "role_nest_configuration")
                else:
                    yield dec.start_point, dec.end_point, ("nestjs",)
        controller = (_COMMON + "Controller") in class_symbols
        service_class = (_COMMON + "Injectable") in class_symbols and not controller
        expected_pipeline = pipeline_methods(cls, bindings, class_symbols) if application else set()
        for member in body.named_children:
            if member.type != "method_definition":
                continue
            block = member.child_by_field_name("body")
            instance_method = block is not None and not any(c.type in ("static", "get", "set") for c in member.children)
            member_decs = decorators(member)
            is_http = False
            is_non_http = False
            for dec in member_decs:
                symbol = _decorator_import(dec, bindings)
                if symbol in _METHOD_DECORATORS:
                    yield dec.start_point, dec.end_point, ("nestjs",)
                    if symbol in _NON_HTTP_HANDLERS:
                        is_non_http = True
                if controller and instance_method and symbol in _HTTP:
                    is_http = True
                    block_row, block_col = block.start_point
                    yield dec.start_point, (block_row, block_col + 1), ("nestjs", "rest_server")
                    if any(c.type not in ("comment", "empty_statement") for c in block.named_children):
                        yield dec.start_point, block.end_point, ("impl_http_handler", "impl_nest_handler")
            if application and instance_method and not is_http:
                name_node = member.child_by_field_name("name")
                method_name = name_node.text.decode("utf-8") if name_node is not None else ""
                is_pipeline = method_name in expected_pipeline
                if service_class or is_non_http or is_pipeline:
                    tags = nest_method_behavior(
                        member, block,
                        is_service=service_class,
                        non_http_handler=is_non_http,
                        is_pipeline=is_pipeline,
                    )
                    if tags:
                        start = member_decs[0].start_point if member_decs else member.start_point
                        yield start, member.end_point, tags

    for call in bindings.calls:
        fn = call.child_by_field_name("function")
        if fn is not None and bindings.resolve(fn) in _FACTORIES:
            yield fn.start_point, fn.end_point, ("nestjs", "role_nest_startup")
