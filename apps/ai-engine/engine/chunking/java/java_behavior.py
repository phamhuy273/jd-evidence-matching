"""Structural evidence for ranking executable Java application methods."""

import re

from engine.application.evidence.source_kind import is_test_path


_NON_APPLICATION = re.compile(r"(?:^|/)(?:fixtures?|__fixtures__|mocks?|stubs?|generated(?:-sources)?)(?:/|$)", re.I)
_NON_WORKFLOW = re.compile(r"(?:^|/)(?:config(?:uration)?|dtos?)(?:/|$)|(?:Config|Configuration|DTO|Dto)\.java$", re.I)
_BRANCHES = {"if_statement", "switch_expression", "enhanced_for_statement", "for_statement",
             "while_statement", "do_statement", "try_statement", "try_with_resources_statement"}
_TYPES = {"class_body", "interface_body", "enum_body", "annotation_type_body"}
_TRIVIAL_METHOD = re.compile(rb"(?:get|is|set)[A-Z]|^(?:builder|build|toString|equals|hashCode|"
                             rb"stream|collect|map|flatMap|filter|block|requireNonNull|orElse|isPresent)$")
_MUTATIONS = {b"save", b"saveAll", b"saveAndFlush", b"persist", b"merge", b"remove", b"delete", b"deleteById",
              b"insert", b"update", b"executeUpdate", b"flush", b"put", b"add", b"addAll", b"replaceAll",
              b"computeIfAbsent"}
_TRIVIAL_RECEIVERS = {b"log", b"logger", b"LOGGER", b"System.out", b"System.err", b"Objects", b"ResponseEntity"}
_TRANSACTIONS = {"org.springframework.transaction.annotation.Transactional", "jakarta.transaction.Transactional",
                 "javax.transaction.Transactional"}
_SPRING_COMPONENTS = {"org.springframework.stereotype." + n for n in ("Service", "Component", "Controller", "Repository")}
_SPRING_COMPONENTS.update({
    "org.springframework.web.bind.annotation.RestController",
    "org.springframework.web.bind.annotation.RestControllerAdvice",
    "org.springframework.web.bind.annotation.ControllerAdvice",
})
_SPRING_HANDLERS = {
    "org.springframework.web.bind.annotation.ExceptionHandler",
    "org.springframework.scheduling.annotation.Scheduled",
    "org.springframework.context.event.EventListener",
}
_ERROR_ADVICE = {
    "org.springframework.web.bind.annotation.RestControllerAdvice",
    "org.springframework.web.bind.annotation.ControllerAdvice",
}
_EXCEPTION_HANDLER = "org.springframework.web.bind.annotation.ExceptionHandler"


def production_path(path):
    return bool(path) and not (is_test_path(path) or _NON_APPLICATION.search(path))


def _nodes(node):
    stack = [node]
    while stack:
        current = stack.pop()
        # Anonymous/local classes own their behavior. Lambdas inside the method
        # can participate in its flow, e.g. mapping a service response to rows.
        if current.type in _TYPES:
            continue
        yield current
        stack.extend(current.named_children)


def _root_receiver(node):
    """Unwrap chained method calls to their root receiver while ignoring fluent builders."""
    current = node
    depth = 0
    while current is not None and current.type == "method_invocation" and depth < 8:
        member = current.child_by_field_name("name")
        if member is not None and member.text == b"builder":
            return None
        current = current.child_by_field_name("object")
        depth += 1
    if current is not None and current.type in ("identifier", "field_access", "this"):
        return current
    return None


def method_behavior(method, path, annotations, enclosing, *, rest_endpoint):
    body = method.child_by_field_name("body")
    name = method.child_by_field_name("name")
    if (not body or body.has_error or name is None or name.text == b"main" or _NON_WORKFLOW.search(path)
            or "org.springframework.context.annotation.Configuration" in enclosing
            or "org.springframework.context.annotation.Bean" in annotations
            or any(symbol.startswith("org.junit.") for symbol in annotations)):
        return ()
    receivers = set()
    calls = set()
    steps = 0
    branches = mutations = assignments = False
    executable = False
    for statement in body.named_children:
        step = False
        for node in _nodes(statement):
            kind = node.type
            branches |= kind in _BRANCHES
            if kind == "assignment_expression":
                left = node.child_by_field_name("left")
                assignments |= left is not None and left.type in ("field_access", "array_access")
            if kind != "method_invocation":
                continue
            member = node.child_by_field_name("name")
            receiver = node.child_by_field_name("object")
            if member is None:
                continue
            if receiver is not None:
                receiver = _root_receiver(receiver)
                if receiver is None:
                    continue
            obj = receiver.text.removeprefix(b"this.") if receiver is not None else b"this"
            if obj in _TRIVIAL_RECEIVERS:
                continue
            if member.text not in {b"builder", b"build"}:
                executable = True
            if _TRIVIAL_METHOD.match(member.text):
                continue
            step = True
            receivers.add(obj)
            calls.add(member.text)
            mutations |= member.text in _MUTATIONS
        steps += step
    # A fluent builder or single line delegation has one step. Either two
    # distinct collaborating receivers across statements, or decision logic
    # combined with meaningful work, is stronger evidence of an application.
    workflow = ((steps >= 2 and (len(receivers) >= 2 or branches and len(calls) >= 2))
                or (branches and (mutations or assignments))
                or (mutations and bool(_TRANSACTIONS.intersection(annotations))))
    is_error_handler = _EXCEPTION_HANDLER in annotations or bool(_ERROR_ADVICE.intersection(enclosing))
    tags = []
    if workflow and not is_error_handler:
        tags.append("impl_java_workflow")
    if rest_endpoint and (executable or assignments):
        tags.append("impl_http_handler")
    spring_handler = bool(_SPRING_HANDLERS.intersection(annotations)) and (executable or assignments)
    if (tags or spring_handler) and (_SPRING_COMPONENTS.intersection(enclosing)
                                     or "org.springframework.transaction.annotation.Transactional" in annotations):
        tags.append("impl_spring_method")
    return tuple(tags)
