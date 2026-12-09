"""Structural evidence for NestJS services, non-HTTP handlers, pipeline hooks and module configuration."""

import re

from engine.application.evidence.source_kind import is_test_path


_NON_APPLICATION = re.compile(
    r"(?:^|/)(?:fixtures?|__fixtures__|mocks?|__mocks__|stubs?|seeds?|seeders?|generated|dtos?)(?:/|$)"
    r"|(?:Dto|DTO|Mock|Fixture)\.[jt]sx?$",
    re.I,
)
_BRANCHES = {
    "if_statement", "switch_statement", "for_statement", "for_in_statement",
    "while_statement", "do_statement", "try_statement", "ternary_expression",
}
_CLASS_BODIES = {"class_body"}
_MODULE_KEYS = {b"imports", b"controllers", b"providers", b"exports"}
_PIPELINE_METHODS = {
    "@nestjs/common.CanActivate": "canActivate",
    "@nestjs/common.PipeTransform": "transform",
    "@nestjs/common.NestInterceptor": "intercept",
    "@nestjs/common.ExceptionFilter": "catch",
    "@nestjs/common.NestMiddleware": "use",
}
_TRIVIAL_RECEIVERS = {
    b"console", b"Math", b"JSON", b"Object", b"Array", b"String", b"Number",
    b"Boolean", b"Date", b"RegExp", b"Promise", b"Logger", b"logger", b"log",
}
_TRIVIAL_FIELDS = {b"logger", b"log"}
_TRIVIAL_CALLS = {
    b"toString", b"valueOf", b"trim", b"toLowerCase", b"toUpperCase", b"split",
    b"join", b"slice", b"map", b"filter", b"reduce", b"forEach", b"includes",
    b"indexOf", b"startsWith", b"endsWith", b"keys", b"values", b"entries",
    b"log", b"debug", b"verbose", b"warn", b"error", b"info",
}
_TRIVIAL_BARE = {
    b"String", b"Number", b"Boolean", b"Array", b"Object", b"Date", b"Promise",
    b"parseInt", b"parseFloat", b"isNaN", b"setTimeout", b"clearTimeout",
}
_MUTATIONS = {
    b"save", b"create", b"insert", b"update", b"upsert", b"delete", b"remove",
    b"destroy", b"softDelete", b"softRemove", b"execute", b"set", b"del",
    b"publish", b"emit", b"send", b"dispatch", b"push", b"add", b"put",
    b"post", b"patch", b"commit", b"rollback", b"sign", b"signAsync",
    b"hash", b"charge", b"refund", b"notify", b"enqueue", b"broadcast",
}


def production_path(path):
    return bool(path) and not (is_test_path(path) or _NON_APPLICATION.search(path))


def module_has_config(decorator):
    """True when @Module({...}) passes an object literal with recognized module wiring keys."""
    call = next((c for c in decorator.named_children if c.type == "call_expression"), None)
    args = call.child_by_field_name("arguments") if call is not None else None
    if args is None:
        return False
    obj = next((c for c in args.named_children if c.type == "object"), None)
    if obj is None:
        return False
    for entry in obj.named_children:
        if entry.type == "spread_element":
            return True
        key = entry.child_by_field_name("key") or entry.child_by_field_name("name") or entry
        name = key.text[1:-1] if key.type == "string" else key.text
        if name in _MODULE_KEYS:
            return True
    return False


def pipeline_methods(cls, bindings, class_symbols):
    """Return NestJS lifecycle/pipeline/passport method names verified from heritage or @Catch."""
    expected = set()
    if "@nestjs/common.Catch" in class_symbols:
        expected.add("catch")
    heritage = next((c for c in cls.named_children if c.type == "class_heritage"), None)
    if heritage is None:
        return expected
    for clause in heritage.named_children:
        if clause.type == "implements_clause":
            for iface in clause.named_children:
                symbol = bindings.resolve(iface, type_position=True)
                if symbol in _PIPELINE_METHODS:
                    expected.add(_PIPELINE_METHODS[symbol])
        elif clause.type == "extends_clause":
            base = clause.child_by_field_name("value") or next(
                (c for c in clause.named_children if c.type != "comment"), None
            )
            if base is not None and base.type == "call_expression":
                symbol = bindings.resolve(base.child_by_field_name("function"))
                if symbol == "@nestjs/passport.PassportStrategy":
                    expected.add("validate")
                elif symbol == "@nestjs/passport.AuthGuard":
                    expected.update(("canActivate", "handleRequest"))
    return expected


def _nodes(node):
    stack = [node]
    while stack:
        current = stack.pop()
        if current.type in _CLASS_BODIES:
            continue
        yield current
        stack.extend(current.named_children)


def _root_receiver(obj):
    """Resolve root receiver of a member/call chain as (receiver_bytes, is_this_dependency)."""
    current = obj
    depth = 0
    while current is not None and depth < 8:
        if current.type == "call_expression":
            current = current.child_by_field_name("function")
            depth += 1
            continue
        if current.type == "parenthesized_expression" and current.named_children:
            current = current.named_children[0]
            depth += 1
            continue
        if current.type == "await_expression" and current.named_children:
            current = current.named_children[0]
            depth += 1
            continue
        if current.type == "member_expression":
            inner = current.child_by_field_name("object")
            prop = current.child_by_field_name("property")
            if inner is not None and inner.type == "this" and prop is not None:
                if prop.text in _TRIVIAL_FIELDS:
                    return None, False
                return b"this." + prop.text, True
            current = inner
            depth += 1
            continue
        if current.type == "this":
            return b"this", False
        if current.type == "identifier":
            if current.text in _TRIVIAL_RECEIVERS:
                return None, False
            return current.text, False
        return None, False
    return None, False


def nest_method_behavior(member, block, *, is_service, non_http_handler, is_pipeline):
    """Return ('nestjs', 'impl_nest_service') for executable NestJS service, pipeline or non-HTTP methods."""
    if block is None or block.has_error:
        return ()
    name_node = member.child_by_field_name("name")
    if name_node is None or name_node.text == b"constructor":
        return ()
    is_async = any(c.type == "async" for c in member.children)
    receivers = set()
    calls = set()
    steps = 0
    branches = throws = has_await = mutations = assignments = executable = dep_call = False

    for statement in block.named_children:
        if statement.type in ("comment", "empty_statement"):
            continue
        step = False
        for node in _nodes(statement):
            kind = node.type
            if kind in _BRANCHES:
                branches = True
            elif kind == "throw_statement":
                throws = True
            elif kind == "await_expression":
                has_await = True
            elif kind in ("assignment_expression", "augmented_assignment_expression"):
                left = node.child_by_field_name("left")
                if left is not None and left.type in ("member_expression", "subscript_expression"):
                    assignments = True
            elif kind == "call_expression":
                fn = node.child_by_field_name("function")
                if fn is None:
                    continue
                if fn.type == "member_expression":
                    prop = fn.child_by_field_name("property")
                    obj = fn.child_by_field_name("object")
                    if prop is None or obj is None:
                        continue
                    recv, is_dep = _root_receiver(obj)
                    if recv is None:
                        continue
                    if is_dep:
                        dep_call = True
                    executable = True
                    if prop.text in _TRIVIAL_CALLS:
                        continue
                    step = True
                    receivers.add(recv)
                    calls.add(prop.text)
                    mutations |= prop.text in _MUTATIONS
                elif fn.type == "identifier":
                    if fn.text in _TRIVIAL_BARE:
                        continue
                    executable = True
                    step = True
                    receivers.add(fn.text)
                    calls.add(fn.text)
                    mutations |= fn.text in _MUTATIONS
        steps += step

    if non_http_handler and (executable or assignments or throws):
        return ("nestjs", "impl_nest_service")
    if is_pipeline and (executable or assignments or branches or throws):
        return ("nestjs", "impl_nest_service")
    if is_service:
        workflow = (
            (steps >= 2 and (len(receivers) >= 2 or (branches and len(calls) >= 2) or mutations))
            or (branches and (mutations or assignments or throws or dep_call))
            or (dep_call and (has_await or is_async or mutations))
        )
        if workflow:
            return ("nestjs", "impl_nest_service")
    return ()
