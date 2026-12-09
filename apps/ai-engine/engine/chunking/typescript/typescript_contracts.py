"""Bind API input/output evidence to a named, visibly typed object declaration."""

import re


_DIRECTION = re.compile(r"(Request|Response)(?:Body|Dto|DTO|Payload|Data)?$")
_OPAQUE = {b"any", b"unknown", b"never", b"object", b"null", b"undefined", b"void"}


def contract_witness(node):
    if node.has_error:
        return None
    name = node.child_by_field_name("name")
    body = node.child_by_field_name("body") or node.child_by_field_name("value")
    if name is None or body is None or body.type not in ("interface_body", "object_type"):
        return None
    direction = _DIRECTION.search(name.text.decode("utf-8"))
    if not direction:
        return None
    for field in body.named_children:
        annotation = field.child_by_field_name("type")
        if field.type != "property_signature" or annotation is None or not annotation.named_children:
            continue
        if annotation.named_children[0].text.strip() not in _OPAQUE:
            return name.start_point, field.end_point, ("role_ts_" + direction.group(1).lower() + "_contract",)
    return None


def contract_witnesses(root):
    pending = [root]
    while pending:
        node = pending.pop()
        if node.type in ("interface_declaration", "type_alias_declaration"):
            witness = contract_witness(node)
            if witness:
                yield witness
        else:
            pending.extend(node.named_children)


def _request_options_positions(root, bindings):
    clients = {}
    for statement in root.named_children:
        fn = statement.child_by_field_name("declaration") if statement.type == "export_statement" else statement
        if fn is None or fn.type != "function_declaration" or fn.has_error:
            continue
        params = fn.child_by_field_name("parameters")
        positions = []
        for i, param in enumerate(p for p in params.named_children if p.type != "comment"):
            hint = param.child_by_field_name("type")
            if hint is not None and len(hint.named_children) == 1:
                ref = hint.named_children[0]
                if ref.text == b"RequestInit" and bindings.binding_scope(ref) is None:
                    positions.append(i)
        if len(positions) == 1 and fn.child_by_field_name("body") is not None:
            clients[fn] = positions[0]
    return clients


def _serialized_body(options, bindings):
    members = {pair.child_by_field_name("key").text: pair.child_by_field_name("value")
               for pair in options.named_children if pair.type == "pair"}
    body = members.get(b"body")
    if body is None or body.type != "call_expression":
        return None
    serializer = body.child_by_field_name("function")
    args = body.child_by_field_name("arguments")
    if serializer.type != "member_expression" or args is None or len(args.named_children) != 1:
        return None
    owner = serializer.child_by_field_name("object")
    prop = serializer.child_by_field_name("property")
    if owner.text != b"JSON" or bindings.binding_scope(owner) is not None or prop.text != b"stringify":
        return None
    payload = args.named_children[0]
    hint = bindings.parameter_type(payload) if payload.type == "identifier" else None
    if hint is None or len(hint.named_children) != 1 or hint.named_children[0].type not in ("type_identifier", "object_type", "generic_type"):
        return None
    return hint.parent.start_point, body.end_point, ("role_ts_request_contract",)


def request_body_witnesses(root, bindings):
    """A typed parameter becomes the JSON body of fetch or a local RequestInit-typed client."""
    clients = _request_options_positions(root, bindings)
    for call in bindings.calls:
        callee = call.child_by_field_name("function")
        if callee is None or callee.type != "identifier" or call.has_error:
            continue
        position = clients.get(bindings.declaration_for(callee))
        if callee.text == b"fetch" and bindings.binding_scope(callee) is None:
            position = 1
        args = call.child_by_field_name("arguments")
        if position is None or args is None:
            continue
        values = [value for value in args.named_children if value.type != "comment"]
        if position >= len(values) or values[position].type != "object":
            continue
        witness = _serialized_body(values[position], bindings)
        if witness is not None:
            yield witness
