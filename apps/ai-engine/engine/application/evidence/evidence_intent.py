"""Describe what a JD asks for and what a cited, technology-eligible chunk demonstrates."""

import re

from engine.application.evidence.evidence_scope import _fold_context, required_tags, technology_mentions
from engine.application.evidence.evidence_signals import _code_without_prose
from engine.application.evidence.source_kind import source_kind


_CLAUSE = re.compile(r"[;\n]+|(?<=[.!?])\s+|(?:,|\b(?:and|va)\b)\s+(?=(?:write|test|implement|build|"
                     r"optimi[sz]e|configure|develop|verify|viet|kiem thu|toi uu|cau hinh|xay dung|phat trien)\b)")
_DATABASE = {"MySQL", "PostgreSQL", "SQL", "Redis", "JPA/Hibernate", "TypeORM", "Prisma", "Spring Data"}
_ORMS = {"JPA/Hibernate", "TypeORM", "Prisma", "Spring Data"}
_TEST_TOOLS = {"JUnit", "Mockito", "MockMvc", "pytest"}
_WORK = re.compile(r"\b(?:phat trien|xay dung|trien khai|lap trinh|tich hop|thiet ke|phuc vu|tao|viet|"
                   r"build(?:ing)?|develop(?:ing)?|implement(?:ation|ing)?|integrat(?:e|ing)|"
                   r"expos(?:e|ing)|consum(?:e|ing)|design(?:ing)?|serv(?:e|ing)|"
                   r"sign(?:ing)?|verify|validat(?:e|ing)|phat hanh|xac minh|xac thuc)\b")
_TEST = re.compile(r"\b(?:tests?|testing|kiem thu|kiem tra tu dong)\b")
_CONFIG = re.compile(r"\b(?:configur\w*|set\s?up|cau hinh|thiet lap)\b")
# Packaging an application says nothing about how the other tools in the clause are used.
_PACKAGE = re.compile(r"\b(?:dong goi|containeri[sz]\w*)\b")
_START = re.compile(r"\b(?:khoi dong|khoi chay|bootstrap\w*|launch\w*|start(?:up|ing)?|run(?:ning)?|chay)\b")
_NO_DUPLICATE = re.compile(r"\b(?:idempoten\w*|do nothing|(?:ignore|skip)(?:\s+\w+){0,2}\s+duplicates?|"
                           r"bo qua(?:\s+\w+){0,4}\s+trung(?:\s+(?:lap|khoa))?|khong (?:ghi|chen) trung)\b")
_LOGIN_FORM = re.compile(r"\b(?:(?:login|log[ -]in|sign[ -]?in)\s+forms?|(?:bieu mau|form)\s+dang nhap)\b")
_OPTIMIZE = re.compile(r"\b(?:toi uu(?: hoa)?|optimi[sz](?:e|ed|ing|ation)|query tun(?:e|ing)|tune queries)\b")
_CONNECT = re.compile(r"\b(?:ket noi|khoi tao ket noi|connect(?:ing|ion|ions)?)\b")
_HTTP_SERVER = re.compile(r"\b(?:https?(?:/2|2)?\s+servers?|(?:may chu|server)\s+https?(?:/2|2)?|"
                          r"serv(?:e|ing)\s+https?\s+requests?)\b")
_NEST_HTTP_SERVER = re.compile(r"\b(?:endpoints?|routes?|controllers?|https?(?:/2)?\s+(?:servers?|apis?|handlers?|controllers?))\b")
_HTTP_CLIENT = re.compile(r"\b(?:https?(?:/2|2)?\s+clients?|(?:send|make|gui)\s+(?:(?:a|an|outgoing|cac)\s+)*"
                          r"(?:https?\s+requests?|yeu cau\s+https?)|goi\s+(?:cac\s+)?api\s+(?:ben ngoai|ben thu ba))\b")
_ACCESS = re.compile(r"\b(?:authenticat\w*|authori[sz]\w*|access control|permissions?|"
                     r"xac thuc|phan quyen|quyen truy cap)\b")
_AUTH_ASSERT = re.compile(r"\.andExpect\s*\(\s*(?:(?:[\w.]+\.)?status\s*\(\s*\)\s*\.\s*"
                          r"(?:isUnauthorized\s*\(\s*\)|isForbidden\s*\(\s*\)|is\s*\(\s*40[13]\s*\))"
                          r"|(?:[\w.]+\.)?(?:un)?authenticated\s*\()")
_LOGIN_TARGET = re.compile(r'(?<!\\)"/(?:login|signin|sign-in)"')
_MAPPING = re.compile(r"\b(?:anh xa|mo hinh du lieu|(?:map|mapping) (?:\w+ ){0,2}entit(?:y|ies)|"
                      r"(?:defin\w*|model(?:ling|ing)?) (?:\w+ ){0,2}(?:models?|schema|entities))\b")
_CRUD_INTENT = {
    "update": r"updat(?:e|es|ing)|cap nhat", "delete": r"delet(?:e|es|ing)|xoa",
    "read": r"fetch(?:ing)?|retriev(?:e|ing)|read(?:ing)?|truy van|lay du lieu",
    "create": r"creat(?:e|ing)|insert(?:ing)?|them moi",
}
_APPLICATION_SEED = re.compile(r"(?:^|/)(?:fixtures|seeds?|seeders|__mocks__)(?:/|\.[^/]+$)", re.I)


def _skill_clause(name, context):
    text = _fold_context(context)
    parts = [part for part in _CLAUSE.split(text) if part.strip()]
    if len(parts) > 1:
        # A second action can belong to a different skill ("build REST APIs and write JUnit tests").
        mentions = [{skill for _, _, skill in technology_mentions(part)} for part in parts]
        if any(skills and name not in skills for skills in mentions):
            matching = [part for part, skills in zip(parts, mentions) if name in skills]
            if matching:
                return " ".join(matching)
    return text


def evidence_intent(name, category, context):
    """Use the approved clause and technology to interpret common Vietnamese and English requests."""
    words = _skill_clause(name, context)
    if name == "TypeScript" and re.search(r"\b(?:typed|types?|interfaces?|contracts?|dto|kieu|hop dong|dinh nghia)\b", words):
        incoming = re.search(r"\b(?:requests?|dau vao|du lieu yeu cau)\b", words)
        outgoing = re.search(r"\b(?:responses?|phan hoi|dau ra)\b", words)
        if incoming and outgoing:
            return "api_contracts"
        if incoming or outgoing:
            return "request_contract" if incoming else "response_contract"
    if name in _DATABASE and _OPTIMIZE.search(words):
        return "optimization"
    if name in _TEST_TOOLS or _TEST.search(words):
        if name in ("MockMvc", "JUnit", "Spring Security") and _ACCESS.search(words):
            return "security_test"
        return "testing"
    if name in ("HTML", "Thymeleaf") and _LOGIN_FORM.search(words):
        return "login_form"
    if name == "PostgreSQL" and re.search(r"\bjsonb\b", words):
        if re.search(r"\b(?:writ(?:e|es|ing)|persist(?:s|ing|ence)?|stor(?:e|ing)|luu(?: tru)?|ghi)\b", words):
            return "jsonb_write"
        if re.search(r"\b(?:map(?:s|ping)?|columns?|schema|cot|anh xa)\b", words):
            return "jsonb_mapping"
    if (name == "PostgreSQL" and _NO_DUPLICATE.search(words)
            and re.search(r"\b(?:insert(?:s|ion|ing)?|chen|them(?: moi)?|on conflict)\b", words)):
        return "idempotent_insert"
    if name == "Redis" and re.search(r"\b(?:publish\w*|gui (?:tin nhan|thong diep)|phat (?:tin|thong diep))\b", words):
        return "publish"
    if name == "Redis" and re.search(r"\b(?:subscrib\w*|dang ky kenh|nhan (?:tin nhan|thong diep))\b", words):
        return "subscribe"
    if name in _ORMS:
        if _MAPPING.search(words):
            return "mapping"
        for intent, pattern in _CRUD_INTENT.items():
            if re.search(r"\b(?:" + pattern + r")\b", words):
                return intent
    if name in _DATABASE and _CONNECT.search(words):
        return "connection"
    if name == "Node.js":
        server, client = _HTTP_SERVER.search(words), _HTTP_CLIENT.search(words)
        if bool(server) != bool(client):
            return "http_server" if server else "http_client"
    if name == "NestJS":
        server = (
            any(tech == "REST API" for _, _, tech in technology_mentions(words))
            or bool(_HTTP_SERVER.search(words))
            or bool(_NEST_HTTP_SERVER.search(words))
        )
        client = bool(_HTTP_CLIENT.search(words))
        if server != client:
            return "http_server" if server else "http_client"
    if name == "JWT":
        jwt_tags = set(required_tags(name, category, context))
        if jwt_tags & {"jwt_sign", "jwt_verify", "jwt_decode"}:
            return "implementation"
        if "jwt_config" in jwt_tags:
            return "configuration"
    if _CONFIG.search(words) or name == "Docker" and _PACKAGE.search(words):
        if name == "Spring Security" and _ACCESS.search(words):
            return "auth_configuration"
        return "configuration"
    if name in ("Spring Boot", "Node.js", "NestJS") and _START.search(words):
        return "startup"
    if _WORK.search(words):
        return "implementation"
    return "technology"


_ROLE_TAGS = {
    "TypeScript": {"request_contract": ("role_ts_request_contract",), "response_contract": ("role_ts_response_contract",)},
    "Java": {"implementation": ("impl_java_workflow", "impl_http_handler")},
    "Spring Boot": {"implementation": ("impl_spring_method",), "startup": ("boot_application_anchor",)},
    "REST API": {"implementation": ("impl_http_handler", "role_http_client")},
    "NestJS": {"http_server": ("impl_nest_handler",), "http_client": ("role_http_client",),
               "implementation": ("impl_nest_service",), "configuration": ("role_nest_configuration",),
               "startup": ("role_nest_startup",)},
    "JWT": {"implementation": ("jwt_sign", "jwt_verify", "jwt_decode"), "configuration": ("jwt_config",)},
    "JPA/Hibernate": {"mapping": ("role_jpa_mapping",), "query_definition": ("role_jpa_query",)},
    "Redis": {r: ("role_redis_" + t,) for r, t in (("publish", "publish"), ("subscribe", "subscribe"),
                                                   ("implementation", "operation"), ("connection", "connection"))},
    "Node.js": {"implementation": ("role_nodejs_operation",), "http_server": ("role_nodejs_http_server",),
                "http_client": ("role_nodejs_http_client",)},
    "MySQL": {"implementation": ("role_mysql_operation",), "connection": ("role_mysql_connection",)},
    "PostgreSQL": {"connection": ("role_postgresql_connection",),
                   "idempotent_insert": ("role_postgresql_idempotent_insert",),
                   "jsonb_mapping": ("role_postgresql_jsonb_mapping",)},
    "Thymeleaf": {"login_form": ("role_thymeleaf_login_form",)},
    "HTML": {"login_form": ("role_html_login_form",)},
}
for _name in ("Prisma", "TypeORM"):
    _ROLE_TAGS[_name] = {r: ("role_" + _name.lower() + "_" + ("operation" if r == "implementation" else r),)
                         for r in ("read", "create", "update", "delete", "implementation", "mapping", "connection", "configuration")}
for _name in ("FastAPI", "Django", "Flask", "Spring MVC"):
    _ROLE_TAGS[_name] = {"implementation": ("impl_http_handler",)}


_OPERATIONS = {"implementation", "publish", "subscribe", "read", "create", "update", "delete",
               "http_server", "http_client", "idempotent_insert", "login_form"}


def purpose_tags(name, intent):
    """Secondary source tags for retrieval. They always stay behind the technology eligibility check."""
    roles = _ROLE_TAGS.get(name, {})
    if name == "TypeScript" and intent == "api_contracts":
        return roles["request_contract"] + roles["response_contract"]
    if intent in ("implementation", "optimization", "technology", "testing"):
        return tuple(tag for role, tags in roles.items() if role in _OPERATIONS for tag in tags)
    return roles.get(intent, ())


def role_satisfies(intent, role):
    """A cited action may answer a requirement; none of these labels measure proficiency."""
    if intent == "api_contracts":
        return role in ("request_contract", "response_contract", "api_contracts")
    if role == "api_contracts" and intent in ("request_contract", "response_contract"):
        return True
    if intent == "technology":
        return True
    if intent == "implementation":
        # Access rules for HttpSecurity are how Spring Security is implemented.
        return role in _OPERATIONS or role == "auth_configuration"
    if intent == "testing":
        return role in ("test", "security_test")
    if intent == "configuration":
        return role in ("configuration", "auth_configuration")
    return intent == role


def role_priority(intent, role):
    """Descending evidence tiers. Cosine can break ties within a tier."""
    if intent != "technology" and role_satisfies(intent, role):
        return 5
    if role in _OPERATIONS or role in ("mapping", "jsonb_mapping", "query_definition"):
        return 3
    if role in ("startup", "configuration", "auth_configuration", "connection", "usage"):
        return 2
    if role == "declaration":
        return 1
    return 0


_TEST_CLASS = re.compile(r"@(?:[\w.]+\.)?(?:Test|ParameterizedTest|RepeatedTest)\b")
_HTTP_RULES = re.compile(r"\b(?:(?:SecurityFilterChain|SecurityWebFilterChain|void)\s+\w+\s*\([^)]*\b(?:Server)?HttpSecurity\b)")
_AUTH_WORK = re.compile(r"\bSecurityContextHolder\b[^;]*\.\s*setAuthentication\s*\(|\.\s*setAuthentication\s*\(|"
                        r"\bauthenticationManager\s*\.\s*authenticate\s*\(|\bUserDetails\s+loadUserByUsername\s*\(|"
                        r"@(?:[\w.]+\.)?(?:PreAuthorize|PostAuthorize)\b", re.I)
_REACT_STATE = re.compile(r"\buse(?:State|Reducer|Effect|LayoutEffect|Context|Memo|Callback|Ref|Transition|"
                          r"SyncExternalStore|[A-Z]\w*(?:Query|Mutation|Selector|Dispatch|Form))\s*(?:<[^()]*>)?\s*\(")
_REACT_BEHAVIOUR = re.compile(r"\bon[A-Z]\w*\s*=\s*\{|\.map\s*\(|\{[^{}]*(?:&&|\?)[^{}]*<\s*\w")


_SCRIPT_KINDS = {"AST_FUNCTION", "AST_ARROW_FUNCTION", "AST_FUNCTION_EXPR", "AST_METHOD", "AST_ARROW_METHOD",
                 "AST_COMPONENT_WRAPPER", "AST_EXPORT_DEFAULT"}


def _script_logic(path, kind, code):
    """A function that decides, waits or transforms, as opposed to types, constants and tool settings."""
    if kind not in _SCRIPT_KINDS or re.search(r"\.d\.ts$|(?:\.config|rc)\.[cm]?[jt]sx?$", path, re.I):
        return False
    body = _code_without_prose(code, "java")
    return (sum(bool(line.strip()) for line in body.splitlines()) >= 4
            and bool(re.search(r"\b(?:if|for|while|switch|try|await|yield)\b|\.(?:map|filter|reduce|forEach|then)\s*\(", body)))


def _react_component(kind, code):
    """State, effects, events or derived markup. Static markup alone stays a plain use of React."""
    if kind.startswith("CONFIG_") or kind == "AST_TYPES":
        return False
    structural = _code_without_prose(code, "java")
    if re.search(r"\b(?:createRoot|hydrateRoot)\s*\(|\bReactDOM\s*\.\s*render\s*\(", structural):
        return False
    return bool(_REACT_STATE.search(structural)
                or re.search(r"<\s*[A-Za-z]", structural) and _REACT_BEHAVIOUR.search(structural))


def evidence_role(name, path, kind, code, tags, *, intent=None):
    """Classify evidence already verified for this skill; do not infer a technology from these roles."""
    source = source_kind(path, kind)
    if source == "test_configuration":
        return "auxiliary"
    if source == "test" or name in _TEST_TOOLS:
        active = bool(set(tags) & {"role_test_assertion", "jwt_test_sign", "jwt_test_verify", "jwt_test_decode"})
        if kind in ("AST_METHOD", "AST_FUNCTION", "AST_ARROW_FUNCTION", "PYTHON_MODULE"):
            check_access = name in ("MockMvc", "JUnit", "Spring Security") and "mockmvc" in tags
            body = _code_without_prose(_LOGIN_TARGET.sub("LOGIN_REDIRECT_TARGET", code) if check_access else code,
                                       "python" if path.endswith(".py") else "java")
            if check_access and re.search(r"\.perform\s*\(", body):
                for statement in body.split(";"):
                    if not re.search(r"\.perform\s*\(", statement):
                        continue
                    redirects = (re.search(r"\.is3xxRedirection\s*\(\s*\)", statement)
                                 and re.search(r"\.andExpect\s*\(\s*(?:[\w.]+\.)?redirectedUrl\s*\(\s*LOGIN_REDIRECT_TARGET\s*\)", statement))
                    if _AUTH_ASSERT.search(statement) or redirects:
                        return "security_test"
            active = active or bool(re.search(r"\b(?:assert\w*|expect|verify|andExpect|perform)\b\s*(?:\(|\s+\w)", body))
        elif kind == "AST_CLASS_DECLARATION" and _TEST_CLASS.search(code):
            # Classes with @Nested groups are indexed as whole windows rather than single methods.
            body = _code_without_prose(code, "java")
            active = active or bool(re.search(r"\b(?:assert\w*|verify|andExpect)\s*\(", body))
        return "test" if active else "declaration"
    if _APPLICATION_SEED.search(path):
        return "auxiliary"
    roles = {role for role, signals in _ROLE_TAGS.get(name, {}).items() if any(t in tags for t in signals)}
    if roles:
        if roles == {"request_contract", "response_contract"}:
            return "api_contracts"
        if intent in roles:
            return intent
        # Preserve specific actions if a window contains both a client constructor and its operation.
        return min(roles, key=lambda r: (-role_priority("technology", r), r))
    if kind == "CONFIG_PRISMA" and name == "Prisma" and re.match(r"\s*model\s+\w+\s*\{", code):
        return "mapping"
    if name == "Node.js" and kind in ("CONFIG_NODE_PACKAGE", "CONFIG_DOCKERFILE"):
        return "startup"
    if kind.startswith("CONFIG_"):
        if name in ("MySQL", "PostgreSQL", "Redis") and kind in ("CONFIG_SPRING_PROPERTIES", "CONFIG_SPRING_YAML"):
            return "connection"
        return "configuration"
    if name == "Spring Security" and "springsecurity" in tags:
        structural = _code_without_prose(code, "java")
        if _AUTH_WORK.search(structural):
            return "implementation"
        if (_HTTP_RULES.search(structural)
                and re.search(r"\.(?:authorize\w*|authentication\w*|csrf|oauth2\w*|formLogin|httpBasic)\s*\(", structural)):
            if re.search(r"\.(?:authenticated|hasRole|hasAnyRole|hasAuthority|hasAnyAuthority|authenticationProvider|"
                         r"oauth2ResourceServer|oauth2Login|formLogin|httpBasic)\s*\(", structural):
                return "auth_configuration"
            return "configuration"
    if name == "React" and "react" in tags and _react_component(kind, code):
        return "implementation"
    if name in ("JavaScript", "TypeScript") and intent == "implementation" and _script_logic(path, kind, code):
        return "implementation"
    if kind == "SQL_SOURCE" and name in ("SQL", "PostgreSQL", "MySQL"):
        statement = _code_without_prose(code, "sql")
        if re.search(r"(?im)^\s*CREATE\s+(?:UNIQUE\s+)?(?:TABLE|INDEX)\b", statement):
            return "mapping"
        if re.search(r"(?im)^\s*(?:SELECT\s+[\w*]|INSERT\s+INTO\b|UPDATE\s+\w+\s+SET\b|DELETE\s+FROM\b)", statement):
            return "implementation"
    if name == "JPA/Hibernate" and kind == "AST_INTERFACE":
        structural = _code_without_prose(code, "java")
        if re.search(r"\b(?:find|count|exists)(?:All)?By[A-Z]\w*\s*\(", structural):
            return "query_definition"
    if kind in ("AST_CLASS_HEADER", "AST_CLASS_DECLARATION", "AST_INTERFACE", "AST_FIELD", "AST_TYPES"):
        return "declaration"
    return "usage"
