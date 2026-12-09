"""Resolve directly imported JS/TS symbols used as technology evidence in one file."""

from collections import defaultdict
from dataclasses import dataclass
from engine.chunking.typescript.js_database import JS_DB_CLIENT_FACTORIES


def _text(node):
    return node.text.decode("utf-8") if node is not None else ""


def _ancestors(node):
    while node is not None:
        yield node
        node = node.parent


_CLASSES = {"class", "class_declaration", "abstract_class_declaration"}
_FUNCTIONS = {"function_declaration", "function_expression", "generator_function",
              "generator_function_declaration", "method_definition", "arrow_function"}
_SCOPES = _CLASSES | _FUNCTIONS | {"program", "statement_block", "catch_clause", "for_statement",
                                 "for_in_statement", "switch_body", "internal_module", "module"}
_NAMES = {"identifier", "type_identifier", "shorthand_property_identifier_pattern"}
_SIGN_JWT_SETTERS = {"jose.SignJWT#instance." + name for name in (
    "setProtectedHeader", "setIssuedAt", "setIssuer", "setSubject", "setAudience",
    "setExpirationTime", "setJti", "setNotBefore")}


@dataclass(frozen=True)
class _Binding:
    symbol: str | None = None
    expr: object = None
    instance: bool = False
    member: str | None = None
    type_only: bool = False
    decorators: tuple = ()
    declaration: object = None


def _static(node):
    return any(part.type == "static" for part in node.children)


def _patterns(pattern, key=None):
    if pattern is None:
        return
    if pattern.type in _NAMES:
        yield _text(pattern), key
    elif pattern.type == "pair_pattern":
        prop = pattern.child_by_field_name("key")
        yield from _patterns(pattern.child_by_field_name("value"), _text(prop))
    elif pattern.type in {"assignment_pattern", "object_assignment_pattern"}:
        yield from _patterns(pattern.child_by_field_name("left"), key)
    else:
        for child in pattern.named_children:
            member = _text(child) if child.type == "shorthand_property_identifier_pattern" else None
            yield from _patterns(child, member)


class TypescriptBindings:
    """Only statically bound names resolve. Unknown, shadowed or reassigned values do not."""

    def __init__(self, root):
        self._scopes = defaultdict(dict)
        self._fields = defaultdict(dict)
        self._methods = defaultdict(set)
        self._base = {}
        self.calls = []
        self.constructors = []
        self._resolved = {}
        writes = []
        field_writes = defaultdict(list)
        pending = [(root, root)]
        while pending:
            node, scope = pending.pop()
            kind = node.type
            if kind == "import_statement":
                self._imports(node, scope)
                continue
            if kind in {"class_declaration", "abstract_class_declaration", "function_declaration",
                        "generator_function_declaration", "interface_declaration", "type_alias_declaration",
                        "enum_declaration"}:
                self._bind(scope, _text(node.child_by_field_name("name")), _Binding(declaration=node))
            if kind in _CLASSES:
                heritage = next((c for c in node.named_children if c.type == "class_heritage"), None)
                if heritage is not None and heritage.named_children:
                    clause = heritage.named_children[0]
                    base = clause.child_by_field_name("value") if clause.type == "extends_clause" else clause
                    self._base[node.child_by_field_name("body")] = base
            if kind == "method_definition" and node.parent.type == "class_body":
                self._methods[node.parent].add((_static(node), _text(node.child_by_field_name("name"))))
            if kind in _SCOPES:
                scope = node
            if kind in {"function_expression", "generator_function", "class"}:
                self._bind(scope, _text(node.child_by_field_name("name")), _Binding())
            if kind == "variable_declarator":
                self._variable(node, scope)
            elif kind in ("required_parameter", "optional_parameter"):
                self._parameter(node, scope)
            elif kind in {"public_field_definition", "field_definition"}:
                self._field(node)
            elif kind == "catch_clause":
                for name, _ in _patterns(node.child_by_field_name("parameter")):
                    self._bind(scope, name, _Binding())
            elif kind == "type_parameter":
                self._bind(scope, _text(node.child_by_field_name("name")), _Binding())
            elif kind in _FUNCTIONS:
                params = node.child_by_field_name("parameters")
                bare = node.child_by_field_name("parameter")
                for pattern in ([bare] if bare is not None else (params.named_children if params else [])):
                    # JavaScript grammar has bare identifiers/patterns; TypeScript wraps them.
                    if pattern.type in _NAMES | {"object_pattern", "array_pattern", "assignment_pattern", "rest_pattern"}:
                        for name, _ in _patterns(pattern):
                            self._bind(scope, name, _Binding())
            elif kind in ("assignment_expression", "augmented_assignment_expression", "update_expression"):
                target = node.child_by_field_name("left") or node.child_by_field_name("argument")
                if target is not None and target.type in _NAMES | {"object_pattern", "array_pattern"}:
                    writes.extend((target, name) for name, _ in _patterns(target))
                elif target is not None and target.type == "member_expression":
                    receiver = target.child_by_field_name("object")
                    owner = self._this_owner(receiver) if receiver and receiver.type == "this" else None
                    if owner is not None:
                        key = (owner.parent, _static(owner), _text(target.child_by_field_name("property")))
                        field_writes[key].append((owner, node))
            elif kind == "call_expression":
                self.calls.append(node)
            elif kind == "new_expression":
                self.constructors.append(node)
            pending.extend((child, scope) for child in reversed(node.named_children))
        # Conservatively reject mutable or reassigned aliases; do not infer runtime control flow.
        for where, name in writes:
            scope = self._lookup_scope(where, name)
            if scope is not None:
                self._scopes[scope][name] = _Binding()
        for (body, static, name), assignments in field_writes.items():
            binding = _Binding()
            if len(assignments) == 1:
                owner, assignment = assignments[0]
                if (_text(owner.child_by_field_name("name")) == "constructor"
                        and assignment.type == "assignment_expression"):
                    binding = _Binding(expr=assignment.child_by_field_name("right"))
            self._fields[body][static, name] = binding

    def _bind(self, scope, name, binding):
        if name:
            table = self._scopes[scope]
            table[name] = _Binding() if name in table else binding

    def _imports(self, node, scope):
        module = _text(node.child_by_field_name("source"))[1:-1]
        clause = next((c for c in node.named_children if c.type == "import_clause"), None)
        if not clause:
            return
        type_only = any(c.type == "type" for c in node.children)
        for part in clause.named_children:
            if part.type == "identifier":
                # jsonwebtoken is a CommonJS export used via default interop.
                symbol = module if module == "jsonwebtoken" else module + ".default"
                self._bind(scope, _text(part), _Binding(symbol=symbol, type_only=type_only))
            elif part.type == "namespace_import":
                self._bind(scope, _text(part.named_children[-1]), _Binding(symbol=module, type_only=type_only))
            elif part.type == "named_imports":
                for item in part.named_children:
                    if item.type != "import_specifier":
                        continue
                    name = item.child_by_field_name("name")
                    local = item.child_by_field_name("alias") or name
                    self._bind(scope, _text(local), _Binding(symbol=module + "." + _text(name),
                               type_only=type_only or any(c.type == "type" for c in item.children)))

    def _variable(self, node, scope):
        parent = node.parent
        constant = any(part.type == "const" for part in parent.children)
        if parent.type == "variable_declaration":  # var shadows throughout the function
            scope = next(s for s in _ancestors(scope) if s.type in _FUNCTIONS or s.type == "program")
        value = node.child_by_field_name("value")
        pattern = node.child_by_field_name("name")
        for name, member in _patterns(pattern):
            simple = pattern.type in _NAMES or (
                pattern.type == "object_pattern" and member is not None and all(
                    n.type in {"shorthand_property_identifier_pattern", "pair_pattern", "comment"}
                    and (n.type != "pair_pattern" or (n.child_by_field_name("value") is not None
                                                      and n.child_by_field_name("value").type in _NAMES))
                    for n in pattern.named_children))
            self._bind(scope, name, _Binding(expr=value, member=member) if constant and simple else _Binding())

    def _parameter(self, node, scope):
        pattern = node.child_by_field_name("pattern") or node.child_by_field_name("name")
        hint = node.child_by_field_name("type")
        decorators = tuple(c for c in node.named_children if c.type == "decorator")
        binding = _Binding(expr=hint, instance=True, decorators=decorators) if pattern and pattern.type in _NAMES else _Binding()
        for name, _ in _patterns(pattern):
            self._bind(scope, name, binding)
            if (scope.type == "method_definition" and _text(scope.child_by_field_name("name")) == "constructor"
                    and any(c.type in ("accessibility_modifier", "readonly") for c in node.children)):
                self._fields[scope.parent][False, name] = binding

    def _field(self, node):
        hint = node.child_by_field_name("type")
        value = node.child_by_field_name("value")
        decorators = tuple(c for c in node.named_children if c.type == "decorator")
        binding = _Binding(expr=hint, instance=True, decorators=decorators) if hint or decorators else _Binding(expr=value)
        name = node.child_by_field_name("name") or node.child_by_field_name("property")
        self._fields[node.parent][_static(node), _text(name)] = binding

    def _lookup_scope(self, start, name):
        return next((scope for scope in _ancestors(start) if name in self._scopes.get(scope, ())), None)

    def binding_scope(self, identifier):
        return self._lookup_scope(identifier, _text(identifier))

    def parameter_type(self, identifier):
        scope = self.binding_scope(identifier)
        binding = self._scopes.get(scope, {}).get(_text(identifier))
        if binding and binding.instance and binding.expr is not None and binding.expr.type == "type_annotation":
            return binding.expr
        return None

    def declaration_for(self, identifier):
        binding = self._scopes.get(self.binding_scope(identifier), {}).get(_text(identifier))
        return binding.declaration if binding else None

    @staticmethod
    def _this_owner(node):
        for scope in _ancestors(node):
            if scope.type == "arrow_function":
                continue
            if scope.type in {"method_definition", "public_field_definition", "field_definition"}:
                return scope if scope.parent.type == "class_body" else None
            if scope.type in _FUNCTIONS | _CLASSES | {"class_static_block"}:
                break
        return None

    def resolve(self, node, type_position=False):
        key = node, type_position
        if key not in self._resolved:
            self._resolved[key] = self._resolve(node, type_position, set())
        return self._resolved[key]

    def _resolve(self, node, type_position, seen):
        if node is None or node in seen or len(seen) >= 32:
            return None
        seen.add(node)
        kind = node.type
        if kind in _NAMES:
            name = _text(node)
            scope = self._lookup_scope(node, name)
            binding = self._scopes[scope][name] if scope is not None else None
        elif kind in {"member_expression", "nested_type_identifier"}:
            obj = node.child_by_field_name("object") or node.child_by_field_name("module")
            prop = _text(node.child_by_field_name("property") or node.child_by_field_name("name"))
            if obj is None:
                return None
            if obj.type != "this":
                base = self._resolve(obj, type_position, seen)
                return base + "." + prop if base else None
            owner = self._this_owner(obj)
            binding = self._fields.get(owner.parent, {}).get((_static(owner), prop)) if owner is not None else None
            if owner is not None and binding is None and not _static(owner) and (False, prop) not in self._methods.get(owner.parent, ()):
                base = self._base.get(owner.parent)
                if base is not None and self._resolve(base, False, seen) == "@prisma/client.PrismaClient":
                    return "@prisma/client.PrismaClient#instance." + prop
        elif kind == "new_expression":
            symbol = self._resolve(node.child_by_field_name("constructor"), False, seen)
            return symbol + "#instance" if symbol else None
        elif kind == "call_expression":
            func = node.child_by_field_name("function")
            args = node.child_by_field_name("arguments")
            if (func and _text(func) == "require" and self._lookup_scope(func, "require") is None
                    and args and len(args.named_children) == 1 and args.named_children[0].type == "string"):
                return _text(args.named_children[0])[1:-1]
            # jose's SignJWT builder returns itself for these immutable provenance checks.
            symbol = self._resolve(func, False, seen)
            if symbol in JS_DB_CLIENT_FACTORIES:
                return JS_DB_CLIENT_FACTORIES[symbol]
            if symbol in ("typeorm.DataSource#instance.getRepository", "typeorm.EntityManager#instance.getRepository"):
                return "typeorm.Repository#instance"
            if symbol in _SIGN_JWT_SETTERS:
                return "jose.SignJWT#instance"
            return None
        elif kind == "generic_type" and type_position:
            return self._resolve(node.child_by_field_name("name"), True, seen)
        elif kind in {"parenthesized_expression", "non_null_expression", "type_annotation", "await_expression"} and len(node.named_children) == 1:
            return self._resolve(node.named_children[0], kind == "type_annotation" or type_position, seen)
        else:
            return None
        if not binding or (binding.type_only and not type_position):
            return None
        value = binding.symbol or self._resolve(binding.expr, binding.instance, seen)
        for decorator in binding.decorators:
            call = next((child for child in decorator.named_children if child.type == "call_expression"), None)
            if call is None or self._resolve(call.child_by_field_name("function"), False, set(seen)) != "@nestjs/common.Inject":
                continue
            arguments = call.child_by_field_name("arguments")
            token = next((child for child in arguments.named_children if child.type != "comment"), None) if arguments else None
            if token is not None:
                # An explicit provider token overrides the TypeScript annotation at runtime.
                value = self._resolve(token, False, set(seen))
                break
        if value and binding.instance:
            value += "#instance"
        if value and binding.member:
            value += "." + binding.member
        return value
