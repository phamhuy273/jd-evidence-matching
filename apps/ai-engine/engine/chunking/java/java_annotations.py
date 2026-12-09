"""Resolve the Java annotations used by the technology and HTTP detectors."""

import re
from engine.chunking.java.java_behavior import method_behavior, production_path


_PACKAGES = {
    "org.junit": "Test Before After BeforeClass AfterClass",
    "org.junit.jupiter.api": "Test RepeatedTest TestFactory BeforeEach AfterEach BeforeAll AfterAll",
    "org.junit.jupiter.params": "ParameterizedTest",
    "org.mockito": "Mock Spy InjectMocks Captor",
    "org.springframework.stereotype": "Service Component Repository Controller",
    "org.springframework.context.annotation": "Bean Configuration",
    "org.springframework.beans.factory.annotation": "Autowired Value",
    "org.springframework.boot": "SpringBootConfiguration SpringApplication",
    "org.springframework.boot.autoconfigure": "SpringBootApplication EnableAutoConfiguration",
    "org.springframework.boot.context.properties": "ConfigurationProperties EnableConfigurationProperties",
    "org.springframework.boot.test.context": "SpringBootTest",
    "org.springframework.boot.test.autoconfigure.web.servlet": "AutoConfigureMockMvc WebMvcTest",
    "org.springframework.boot.webmvc.test.autoconfigure": "AutoConfigureMockMvc WebMvcTest",
    "org.springframework.security.config.annotation.web.configuration": "EnableWebSecurity",
    "org.springframework.security.config.annotation.method.configuration": "EnableMethodSecurity EnableGlobalMethodSecurity",
    "org.springframework.security.access.prepost": "PreAuthorize PostAuthorize",
    "org.springframework.http": "ResponseEntity HttpEntity",
    "org.springframework.scheduling.annotation": "Scheduled Async EnableScheduling EnableAsync",
    "org.springframework.context.event": "EventListener",
    "org.springframework.transaction.annotation": "Transactional",
    "jakarta.transaction": "Transactional",
    "javax.transaction": "Transactional",
    "org.springframework.web.bind.annotation": ("RestController RestControllerAdvice ControllerAdvice ExceptionHandler "
                                                "GetMapping PostMapping PutMapping DeleteMapping "
                                                "PatchMapping RequestMapping RequestBody PathVariable ResponseBody"),
    "org.springframework.data.repository": "RepositoryDefinition",
    "org.springframework.data.jpa.repository": "Query Modifying",
}
for _prefix in ("javax", "jakarta"):
    _PACKAGES[_prefix + ".persistence"] = ("Entity Table Column Id GeneratedValue JoinColumn OneToMany ManyToOne "
                                            "ManyToMany OneToOne MappedSuperclass Embeddable")
    _PACKAGES[_prefix + ".ws.rs"] = "GET POST PUT PATCH DELETE Path"
_QUALIFIED = {package + "." + name for package, names in _PACKAGES.items() for name in names.split()}
_IMPORT = re.compile(r"\bimport\s+(?!static\b)([\w.]+(?:\.\*)?)\s*;")
_ANNOTATION = re.compile(r"@\s*([\w$]+(?:\s*\.\s*[\w$]+)*)")
_LOCAL = re.compile(r"@\s*interface\s+([\w$]+)")
_SPRING_WEB = "org.springframework.web.bind.annotation."
_SPRING_ROUTES = {_SPRING_WEB + n + "Mapping" for n in ("Get", "Post", "Put", "Delete", "Patch", "Request")}
_REST_CONTROLLER = _SPRING_WEB + "RestController"
_RESPONSE_BODY = _SPRING_WEB + "ResponseBody"
_ENTITY_TYPES = {"org.springframework.http.ResponseEntity", "org.springframework.http.HttpEntity"}
_BOOT_CLASS = "org.springframework.boot.SpringApplication"
_BOOT_APP = "org.springframework.boot.autoconfigure.SpringBootApplication"
_JPA_TYPES = {p + "." + n for p in ("javax.persistence", "jakarta.persistence")
              for n in ("Entity", "MappedSuperclass", "Embeddable")}
_JPA_FIELDS = {p + "." + n for p in ("javax.persistence", "jakarta.persistence")
               for n in ("Column", "Id", "OneToMany", "ManyToOne", "OneToOne", "ManyToMany", "JoinColumn")}
_JPA_QUERY = "org.springframework.data.jpa.repository.Query"
QUALITY_TAGS = {"impl_java_workflow", "impl_spring_method", "boot_application_anchor",
                "impl_http_handler", "role_jpa_mapping", "role_jpa_query"}
_TYPE_DECLS = {"class_declaration", "interface_declaration", "enum_declaration", "record_declaration",
               "annotation_type_declaration"}


class AnnotationImports:
    def __init__(self, imports):
        self.named = {}
        self.stars = set()
        for imported in _IMPORT.findall(imports):
            package, _, name = imported.rpartition(".")
            if name == "*":
                self.stars.add(package)
            else:
                self.named.setdefault(name, set()).add(imported)

    def resolve(self, name):
        if "." in name:
            return name if name in _QUALIFIED else None
        options = self.named.get(name)
        if options is None:
            # A wildcard from an unknown library may export the same simple name.
            if any(p not in _PACKAGES and not p.startswith("java.") and p != "lombok" for p in self.stars):
                return None
            options = {p + "." + name for p in self.stars} & _QUALIFIED
        if len(options) == 1:
            resolved, = options
            if resolved in _QUALIFIED:
                return resolved
        return None


def _scoped_symbol(name_node, imports, local):
    name = re.sub(r"\s+", "", name_node.text.decode())
    resolved = imports.resolve(name)
    if resolved and "." not in name:
        scope = name_node.parent
        while scope is not None:
            if name in local.get(scope, ()):
                return None
            scope = scope.parent
    return resolved


def _spring_entity_result(method, imports, local):
    result = method.child_by_field_name("type")
    if result is None:
        return False
    if result.type == "generic_type":
        result = result.named_children[0]
    return result.type in ("type_identifier", "scoped_type_identifier") and _scoped_symbol(
        result, imports, local) in _ENTITY_TYPES


def java_annotation_witnesses(root, path=None):
    imports = AnnotationImports("\n".join(n.text.decode() for n in root.named_children
                                         if n.type == "import_declaration"))
    local = {}
    uses = []
    methods = []
    launches = []
    application = production_path(path)
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type in _TYPE_DECLS:
            name = node.child_by_field_name("name")
            if name is not None:
                local.setdefault(node.parent, set()).add(name.text.decode())
        elif node.type == "type_parameter":
            name = next((n for n in node.named_children if n.type == "type_identifier"), None)
            if name is not None:
                local.setdefault(node.parent.parent, set()).add(name.text.decode())
        elif application and node.type == "method_declaration":
            methods.append(node)
        elif application and node.type == "method_invocation":
            name = node.child_by_field_name("name")
            if name is not None and name.text == b"run":
                launches.append(node)
        elif application and node.type in ("variable_declarator", "formal_parameter", "catch_formal_parameter"):
            name = node.child_by_field_name("name")
            if name is not None and name.text == b"SpringApplication":
                scope = node.parent
                while scope.parent is not None and scope.type not in ("block", "class_body", "method_declaration",
                                                                      "catch_clause", "lambda_expression"):
                    scope = scope.parent
                local.setdefault(scope, set()).add("SpringApplication")
        elif node.type in ("annotation", "marker_annotation"):
            name = node.child_by_field_name("name")
            if name is not None:
                uses.append((node, name))
        stack.extend(node.named_children)
    declarations = {}
    for node, name_node in uses:
        resolved = _scoped_symbol(name_node, imports, local)
        if not resolved or resolved in _ENTITY_TYPES or resolved == _BOOT_CLASS:
            continue
        yield node.start_point, name_node.end_point, (resolved,)
        if node.parent.type == "modifiers":
            declarations.setdefault(node.parent.parent, {})[resolved] = node

    rest_methods = set()
    for decl, annotations in declarations.items():
        if decl.type in _TYPE_DECLS and _REST_CONTROLLER in annotations:
            marker = annotations[_REST_CONTROLLER]
            yield marker.start_point, marker.end_point, ("rest_server",)
        if application and decl.type == "class_declaration" and _BOOT_APP in annotations:
            marker = annotations[_BOOT_APP]
            name = decl.child_by_field_name("name")
            if name is not None:
                yield marker.start_point, name.end_point, ("boot_application_anchor",)
        if application and decl.type == "field_declaration" and _JPA_FIELDS.intersection(annotations):
            owner = decl.parent.parent
            if _JPA_TYPES.intersection(declarations.get(owner, {})):
                yield decl.start_point, decl.end_point, ("role_jpa_mapping",)
        if decl.type != "method_declaration":
            continue
        if application and _JPA_QUERY in annotations:
            yield decl.start_point, decl.end_point, ("role_jpa_query",)
        routes = _SPRING_ROUTES.intersection(annotations)
        if not routes:
            continue
        # Stop at this method's declaring body. A nested or anonymous class
        # does not acquire the enclosing class's MVC response semantics.
        owner = decl.parent.parent if decl.parent.parent is not None else None
        enclosing = declarations.get(owner, {})
        if (_REST_CONTROLLER in enclosing or _RESPONSE_BODY in enclosing or _RESPONSE_BODY in annotations
                or _spring_entity_result(decl, imports, local)):
            name = decl.child_by_field_name("name")
            if name is not None:
                rest_methods.add(decl)
                yield min(annotations[r].start_point for r in routes), name.end_point, ("rest_server",)

    for method in methods:
        owner = method.parent.parent
        tags = method_behavior(method, path, declarations.get(method, {}), declarations.get(owner, {}),
                               rest_endpoint=method in rest_methods)
        if tags:
            # A split method cannot pass behavior evidence from an invisible
            # statement to another window. Keep full, citable method spans.
            yield method.start_point, method.end_point, tags
    for call in launches:
        receiver = call.child_by_field_name("object")
        args = call.child_by_field_name("arguments")
        if (receiver is None or _scoped_symbol(receiver, imports, local) != _BOOT_CLASS or not args
                or not args.named_children or args.named_children[0].type != "class_literal"):
            continue
        method = call.parent
        while method is not None and method.type not in {"method_declaration", "class_body", "lambda_expression"}:
            method = method.parent
        if method is None or method.type != "method_declaration":
            continue
        mods = next((c for c in method.named_children if c.type == "modifiers"), None)
        name = method.child_by_field_name("name")
        if name is not None and name.text == b"main" and mods and any(t.type == "static" for t in mods.children):
            yield call.start_point, call.end_point, ("boot_application_anchor",)


def standalone_spring_endpoint(code, imports):
    if "@" not in code:
        return False
    from engine.chunking.core.tree_sitter_loader import ast_loader
    parser = ast_loader.parsers.get("java")
    if parser is None:
        return False
    root = parser.parse((imports + "\n" + code).encode()).root_node
    return any("rest_server" in kinds for _, _, kinds in java_annotation_witnesses(root))


def verified_annotation_code(code, imports, verified):
    """Keep non-annotation code and only expose framework-qualified annotation uses to the rules."""
    if "@" not in code:
        return code
    if verified is None:
        # Legacy/standalone snippets only provide a citation and its explicit file imports.
        symbols = AnnotationImports(imports)
        local = set(_LOCAL.findall(code))
        names = (re.sub(r"\s+", "", m[1]) for m in _ANNOTATION.finditer(code))
        verified = [symbol for name in names if name not in local and (symbol := symbols.resolve(name))]
    return _ANNOTATION.sub(" ", code) + "\n" + "\n".join("@" + name for name in verified)
