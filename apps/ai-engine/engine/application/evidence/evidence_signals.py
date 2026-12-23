"""Tag concrete constructs in the cited snippet. File imports qualify ambiguous symbols only."""

import ast
from functools import lru_cache
from pathlib import PurePosixPath
import re
from textwrap import dedent

from engine.application.evidence.evidence_scope import JWT_TEST_TAGS, language_for_suffix
from engine.application.evidence.evidence_web import express_handler, http_roles, template_tags
from engine.application.evidence.source_kind import is_test_path
from engine.chunking.java.java_annotations import standalone_spring_endpoint, verified_annotation_code
from engine.chunking.python.python_jwt import jwt_callees
from engine.chunking.typescript.nest_jwt import file_jwt_evidence


# Mask string literals and comments so UI labels, documentation and commented-out code cannot count.
_STRING = r"""(?:"{3}[\s\S]*?(?:"{3}|\Z)|'{3}[\s\S]*?(?:'{3}|\Z)|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|\x60(?:\\.|[^\x60\\])*\x60)"""
_TOKENS = {style: re.compile(_STRING + "|" + comments) for style, comments in {
    "java": r"//[^\n]*|/\*[\s\S]*?(?:\*/|\Z)",
    "python": r"\#[^\n]*",
    "sql": r"--[^\n]*|/\*[\s\S]*?(?:\*/|\Z)",
}.items()}
_IMPORT_LINE = re.compile(r"(?m)^\s*(?:import\s+[^;\n]+;?|from\s+[.\w]+\s+import\s+[^\n]+|package\s+[\w.]+;?)\s*$")
_PYTHON_CONTINUED_IMPORT = re.compile(
    r"(?m)^[ \t]*(?:from[ \t]+[\w.]+[ \t]+)?import[ \t]+(?:\([^)]*\)|(?:[^\n]*\\\n)+[^\n]*)"
)
# A concrete construct must be visible in the quoted snippet. The package must also be bound in the file
# for annotations or identifiers that multiple frameworks share, e.g. JUnit vs TestNG's @Test.
_JVM_RULES = (
    ("springboot", r"org\.springframework\.boot\b", r"@(?:[\w.]+\.)?(?:SpringBoot(?:Application|Test|Configuration)|(?:Enable)?ConfigurationProperties|EnableAutoConfiguration)\b|\bSpringApplication(?:Builder)?\s*[.(]"),
    ("springmvc", r"org\.springframework\.(web|stereotype)\b", r"@(?:[\w.]+\.)?(?:RestControllerAdvice|ControllerAdvice|ExceptionHandler|RestController|Controller|GetMapping|PostMapping|PutMapping|DeleteMapping|PatchMapping|RequestMapping|RequestBody|PathVariable)\b"),
    ("springsecurity", r"org\.springframework\.security\b", r"\b(?:SecurityFilterChain|HttpSecurity|WebSecurityConfigurerAdapter|PasswordEncoder|SecurityWebFilterChain|SecurityContextHolder|UsernamePasswordAuthenticationToken|"
     r"AuthenticationManager|AuthenticationProvider|UserDetailsService)\b|@(?:[\w.]+\.)?(?:EnableWebSecurity|EnableMethodSecurity|EnableGlobalMethodSecurity|PreAuthorize|PostAuthorize)\b"),
    ("springdata", r"org\.springframework\.data\b", r"\b(?:CrudRepository|JpaRepository|PagingAndSortingRepository|MongoRepository|RepositoryDefinition)\b|@(?:[\w.]+\.)?(?:Query|Modifying)\b"),
    ("jpa", r"(?:jakarta|javax)\.persistence\b|org\.hibernate\b|org\.springframework\.data\.jpa\b", r"@(?:[\w.]+\.)?(?:Entity|Table|Column|Id|GeneratedValue|JoinColumn|OneToMany|ManyToOne|ManyToMany|OneToOne|MappedSuperclass|Embeddable|Query|Modifying)\b|\b(?:JpaRepository|JpaSpecificationExecutor|EntityManager|SessionFactory)\b"),
    ("junit", r"\borg\.junit\b", r"@(?:[\w.]+\.)?(?:Test|ParameterizedTest|RepeatedTest|TestFactory|BeforeEach|AfterEach|BeforeAll|AfterAll|Before|After)\b|\b(?:Assertions|Assert)\.assert\w+\s*\("),
    ("mockmvc", r"org\.springframework\.(?:test\.web\.servlet|boot\.test\.autoconfigure\.web\.servlet)", r"\b(?:MockMvc|MockMvcBuilders|MockMvcRequestBuilders|MockMvcResultMatchers)\b|@(?:[\w.]+\.)?(?:AutoConfigureMockMvc|WebMvcTest)\b|\b\w*mockMvc\s*\.\s*perform\s*\("),
    ("mockito", r"\borg\.mockito\b", r"@(?:[\w.]+\.)?(?:Mock|Spy|InjectMocks|Captor)\b|\b(?:Mockito\.)?(?:mock|verify|when|given)\s*\("),
    ("spring", r"org\.springframework\b", r"@(?:[\w.]+\.)?(?:Service|Component|Repository|Bean|Configuration|Autowired|Value|Scheduled|Async|EnableScheduling|EnableAsync|EventListener)\b|@org\.springframework\.transaction\.annotation\.Transactional\b"),
)
_JVM_RULES = [(tag, re.compile(pkg), re.compile(use)) for tag, pkg, use in _JVM_RULES]
_RUNNER_TYPE = re.compile(r"(?<![\w.])(?P<package>org\.springframework\.boot\.)?"
                          r"(?P<name>CommandLineRunner|ApplicationRunner)\b")
_RUNNER_IMPORT = re.compile(r"(?m)^\s*import\s+org\.springframework\.boot\.(CommandLineRunner|ApplicationRunner)\s*;")


def _uses_spring_boot_runner(code, imports):
    imported = set(_RUNNER_IMPORT.findall(imports))
    for match in _RUNNER_TYPE.finditer(code):
        if not match["package"] and match["name"] not in imported:
            continue
        prefix, suffix = code[:match.start()], code[match.end():]
        if (re.search(r"\b(?:implements|extends)\s+[\w.,<>\s]*$", prefix)
                or re.search(r"\bnew\s+$", prefix) and re.match(r"\s*\(", suffix)
                or re.match(r"\s+[\w$]+\s*[=(;,)]", suffix)):
            return True
    return False


def _uses_python_jwt(chunk, imports):
    if "uses_python_jwt" in chunk:
        return chunk["uses_python_jwt"]
    # A caller supplying a standalone snippet can provide its known imports.
    if "jwt" not in imports:
        return False
    try:
        return bool(jwt_callees(ast.parse(imports + "\n" + dedent(chunk["chunk_content"]))))
    except (SyntaxError, ValueError, RecursionError):
        return False


def _code_without_prose(text, style):
    def mask(match):
        value = match[0]
        if re.match(r"""^['"\x60](?:https?://[^/\s'"]+)?/(?:api|v\d+)/""", value, re.I):
            return " HTTP_API_PATH "
        return " " + "\n" * value.count("\n")
    masked = _TOKENS[style].sub(mask, text)
    if style == "python":
        masked = _PYTHON_CONTINUED_IMPORT.sub("", masked)
    return _IMPORT_LINE.sub("", masked)


@lru_cache(maxsize=512)
def _postgres_dialect_bindings(imports):
    """Resolve SQLAlchemy's PostgreSQL symbols to their local names, including aliases."""
    symbols = {"JSONB", "ARRAY", "HSTORE", "TSVECTOR", "UUID", "INET", "CITEXT", "insert"}
    module = "sqlalchemy.dialects.postgresql"
    names = set()
    try:
        statements = ast.parse(imports).body
    except SyntaxError:
        return ()
    for stmt in statements:
        if isinstance(stmt, ast.ImportFrom):
            for item in stmt.names:
                name = item.asname or item.name
                if stmt.module == module and item.name in symbols:
                    names.add(name)
                elif stmt.module == "sqlalchemy.dialects" and item.name == "postgresql":
                    names.update(name + "." + symbol for symbol in symbols)
        elif isinstance(stmt, ast.Import):
            for item in stmt.names:
                if item.name == module:
                    names.update((item.asname or module) + "." + symbol for symbol in symbols)
    return tuple(names)


def _postgres_used(code, text, imports, lower_path, chunk_type):
    # DSNs count in deployment settings or in executable DB setup, not standalone UI strings.
    pg_dsn = r"(?:jdbc:)?postgres(?:ql)?(?:\+[a-z0-9_]+)?://"
    pg_image = r"(?:docker\.io/)?(?:library/postgres|postgres|pgvector/pgvector|bitnami/postgresql|postgis/postgis)(?:[:@\s'\"]|$)"
    if chunk_type == "CONFIG_DOCKERFILE":
        return bool(re.search(r"(?im)^\s*FROM\s+" + pg_image, text))
    if chunk_type == "CONFIG_COMPOSE":
        return bool(re.search(r"(?im)^\s*(?:-\s*)?image:\s*['\"]?" + pg_image, text)
                    or re.search(r"(?im)^\s*(?:-\s*)?(?:DATABASE_URL|DB_URL|SQLALCHEMY_DATABASE_URI)\s*[:=]\s*['\"]?" + pg_dsn, text))
    if lower_path.endswith(".sql"):
        return bool(re.search(r"(?i)\b(?:jsonb|bigserial|smallserial|pg_catalog|pgcrypto|plpgsql|timestamptz|pgvector)\b|"
                              r"\bCREATE\s+EXTENSION\b|\bUSING\s+(?:GIN|GIST|HNSW|IVFFLAT)\b|::\s*\w+", code))
    if re.search(r"\b(?:psycopg2?|asyncpg|pgx)\s*\.\s*(?:connect|create_pool|Connect|ConnectConfig)\s*\(", code):
        return True
    if "sqlalchemy.dialects" in imports and lower_path.endswith(".py"):
        if any(re.search(r"(?<![\w.])" + re.escape(name) + r"\b", code) for name in _postgres_dialect_bindings(imports)):
            return True
    if re.search(r"\b(?:org\.postgresql|psycopg2?|asyncpg|postgresql\+|postgresql://|jdbc:postgresql)", imports + "\n" + code):
        if re.search(r"\b(?:connect|create_pool|PGSimpleDataSource|PGConnection|PGobject)\b", code):
            return True
    if re.search(r'''(?:from\s*|require\s*\(\s*|import\s*)["'](?:pg|postgres)["']''', imports):
        if re.search(r"\bnew\s+(?:\w+\.)?(?:Pool|Client)\s*\(|\bpostgres\s*\(", code):
            return True
    direct_call = r"\b(?:create_engine|create_async_engine|connect|create_pool|getConnection)\s*\("
    if re.search(direct_call, code):
        style = "python" if lower_path.endswith(".py") else "java"
        for token in _TOKENS[style].finditer(text):
            if re.match(r"['\"]" + pg_dsn, token[0], re.I) and re.search(
                direct_call + r"\s*f?$", _code_without_prose(text[:token.start()], style)
            ):
                return True
    return False


_DDL_IDENTIFIER = r"[a-z_]\w*"
_DDL_TABLE = rf"(?:{_DDL_IDENTIFIER}\s*\.\s*)?{_DDL_IDENTIFIER}"
_CREATE_TABLE = re.compile(rf"\s*CREATE\s+(?:UNLOGGED\s+|TEMP(?:ORARY)?\s+)?TABLE\s+"
                           rf"(?:IF\s+NOT\s+EXISTS\s+)?{_DDL_TABLE}\s*\(", re.I)
_ALTER_ADD = re.compile(rf"\s*ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?{_DDL_TABLE}\s+ADD\s+"
                        r"(?:COLUMN\s+)?(?:IF\s+NOT\s+EXISTS\s+)?", re.I)
_JSONB_COLUMN = re.compile(rf"\s*(?!(?:check|constraint|primary|unique|foreign|exclude)\b)"
                           rf"{_DDL_IDENTIFIER}\s+(?:pg_catalog\s*\.\s*)?jsonb\b", re.I)


def _jsonb_column_declared(statement):
    # Other databases accept arbitrary type names. Look for additional PostgreSQL dialect evidence.
    if not re.search(r"\bpg_catalog\s*\.|::\s*(?:jsonb|timestamptz|regclass)\b|\b(?:bigserial|timestamptz)\b",
                     statement, re.I):
        return False
    alter = _ALTER_ADD.match(statement)
    if alter:
        return bool(_JSONB_COLUMN.match(statement, alter.end()))
    create = _CREATE_TABLE.match(statement)
    if not create:
        return False
    start = create.end()
    depth = 0
    for token in re.finditer(r"[,()]", statement[start:]):
        position = create.end() + token.start()
        if depth == 0 and token[0] in ",)":
            if _JSONB_COLUMN.match(statement[start:position]):
                return True
            if token[0] == ")":
                break
            start = position + 1
        elif token[0] == "(":
            depth += 1
        elif token[0] == ")":
            depth -= 1
    return False


def _postgres_statement_roles(text):
    # Mask dollar-quoted bodies so function bodies and sample SQL strings cannot supply a witness.
    masked = re.sub(r"(\$[A-Za-z_][\w]*\$|\$\$)[\s\S]*?(?:\1|\Z)", " ", text)
    masked = _TOKENS["sql"].sub(lambda m: " quoted_identifier " if m[0].startswith('"') else " ", masked)
    for statement in masked.split(";"):
        if _jsonb_column_declared(statement):
            yield "role_postgresql_jsonb_mapping"
        # ON CONFLICT is shared with SQLite. Require PostgreSQL syntax in the same INSERT.
        if (re.match(r"\s*INSERT\s+INTO\b", statement, re.I)
                and re.search(r"\bON\s+CONFLICT\b[^;]*?\bDO\s+NOTHING\b", statement, re.I)
                and re.search(r"\bpg_catalog\s*\.|::\s*(?:jsonb|timestamptz|regclass)\b", statement, re.I)):
            yield "role_postgresql_idempotent_insert"


def chunk_evidence_tags(chunk):
    path = chunk["file_path"].lower()
    kind, text = chunk["chunk_type"], chunk["chunk_content"]
    if kind == "PROJECT_CONTEXT":
        return []
    if kind == "CONFIG_DATABASE_IMAGE":
        return chunk.get("database_tags", [])
    if kind in ("CONFIG_SPRING_PROPERTIES", "CONFIG_SPRING_YAML", "KOTLIN_SOURCE", "CONFIG_PRISMA", "CONFIG_NODE_PACKAGE"):
        return sorted(chunk.get("framework_tags", ()))
    if kind == "HTML_TEMPLATE":
        return sorted(template_tags(text))
    tags = set()
    imports = "\n".join(chunk.get("source_imports", ()))
    if kind in ("CONFIG_DOCKERFILE", "CONFIG_COMPOSE"):
        if kind == "CONFIG_DOCKERFILE" and chunk.get("node_docker_start"):
            tags.add("nodejs")
        tags.update(chunk.get("database_tags", ()))
        if kind == "CONFIG_DOCKERFILE" and re.search(r"(?im)^\s*(?:FROM|RUN|COPY|CMD|ENTRYPOINT|EXPOSE|WORKDIR|HEALTHCHECK|ADD|ARG|ENV)\s+\S", text):
            tags.add("docker")
        if kind == "CONFIG_COMPOSE" and re.search(r"(?m)^\s*(?:services|image|build|ports|depends_on|volumes):", text):
            tags.add("docker")
        code = ""
    else:
        lang = language_for_suffix(PurePosixPath(path).suffix)
        style = lang if lang in ("python", "sql") else "java"
        code = _code_without_prose(text, style)
        if not re.search(r"\w", code):
            return []
        tags.add("source")
        if lang:
            tags.add(lang)
        spring_endpoint = False
        if lang == "java":
            spring_endpoint = chunk.get("spring_endpoint")
            if spring_endpoint is None:
                spring_endpoint = standalone_spring_endpoint(text, imports)
            code = verified_annotation_code(code, imports, chunk.get("java_annotations"))
        tags.update(http_roles(chunk["file_path"], lang, code, imports, spring_endpoint=spring_endpoint))
        if lang == "java" or path.endswith((".kt", ".groovy", ".scala")):
            for tag, package, use in _JVM_RULES:
                if use.search(code) and package.search(imports + "\n" + code):
                    tags.add(tag)
            if lang == "java" and _uses_spring_boot_runner(code, imports):
                tags.add("springboot")
            if tags.intersection(("springboot", "springmvc", "springsecurity", "springdata", "mockmvc")):
                tags.add("spring")
            if re.search(r"\borg\.springframework\.security\.oauth2\.jwt\b", imports + "\n" + code):
                # Spring's decoder verifies the signature and claims. A password encoder has the same method name.
                spring_actions = set()
                if re.search(r"\bJwtEncoderParameters\b|\b\w*jwt\w*\s*\.\s*encode\s*\(", code, re.I):
                    spring_actions.add("jwt_sign")
                if re.search(r"\b\w*jwt\w*\s*\.\s*decode\s*\(", code, re.I):
                    spring_actions.add("jwt_verify")
                if re.search(r"\bNimbusJwt(?:Encoder|Decoder)\b", code):
                    spring_actions.add("jwt_config")
                if spring_actions:
                    tags.add("jwt")
                    tags.update(JWT_TEST_TAGS.get(a, a) if is_test_path(path) else a for a in spring_actions)
            if re.search(r"\b(?:io\.jsonwebtoken|com\.auth0\.jwt|com\.nimbusds\.jwt)\b", imports + "\n" + code):
                java_jwt_actions = set()
                if (re.search(r"\b(?:Jwts\s*\.\s*builder|JWT\s*\.\s*create)\s*\(", code)
                        or (re.search(r"\bSignedJWT\b", code) and re.search(r"\.\s*sign\s*\(", code))):
                    java_jwt_actions.add("jwt_sign")
                if (re.search(r"\b(?:Jwts\s*\.\s*parser(?:Builder)?|JWT\s*\.\s*(?:require|verify))\s*\(", code)
                        or (re.search(r"\bSignedJWT\b", code) and re.search(r"\.\s*verify\s*\(", code))):
                    java_jwt_actions.add("jwt_verify")
                if not java_jwt_actions and re.search(r"\b(?:JWT\s*\.\s*decode|SignedJWT\s*\.\s*parse)\s*\(", code):
                    java_jwt_actions.add("jwt_decode")
                if java_jwt_actions:
                    tags.add("jwt")
                    if is_test_path(path):
                        tags.update(JWT_TEST_TAGS.get(a, a) for a in java_jwt_actions)
                    else:
                        tags.update(java_jwt_actions)
        if lang == "java":
            tags.update(chunk.get("database_tags", ()))
            tags.update(chunk.get("behavior_tags", ()))
        if lang == "python":
            tags.update(chunk.get("database_tags", ()))
            if "rest_server" in tags:
                tags.update(chunk.get("behavior_tags", ()))
            if _uses_python_jwt(chunk, imports):
                tags.add("jwt")
            if re.search(r"\bfastapi\b", imports + "\n" + code) and re.search(
                r"\b(?:FastAPI|APIRouter|Depends|Security|HTTPException)\s*\(|@\w+(?:\.\w+)*\.(?:get|post|put|delete|patch|websocket|api_route)\s*\(", code
            ):
                tags.add("fastapi")
            if re.search(r"\bflask\b", imports + "\n" + code) and re.search(r"\b(?:Flask|Blueprint)\s*\(|@\w+\.(?:route|get|post)\s*\(", code):
                tags.add("flask")
            if re.search(r"\bdjango\b", imports + "\n" + code) and re.search(r"\b(?:models\.\w+|path\s*\(|urlpatterns\s*=|(?:List|Detail|Template)View\b)", code):
                tags.add("django")
            if re.search(r"\bpytest\b", imports + "\n" + code) and re.search(r"@pytest\.|\bpytest\.(raises|approx|skip)\s*\(", code):
                tags.add("pytest")
        if lang in ("javascript", "typescript"):
            if "nest_tags" in chunk:
                tags.update(chunk["nest_tags"])
            else:
                # Standalone snippets can carry known imports without a whole-file AST.
                witnesses = file_jwt_evidence(path, imports + "\n" + text)
                tags.update(tag for first, _, found in witnesses if first[0] >= len(imports.splitlines()) for tag in found)
            if is_test_path(path):
                for tag in JWT_TEST_TAGS.keys() & tags:
                    tags.remove(tag)
                    tags.add(JWT_TEST_TAGS[tag])
            if "rest_server" in tags and express_handler(code):
                tags.add("impl_http_handler")
            if re.search(r'''["'](?:react|react-dom)(?:/[^"']*)?["']''', imports) and re.search(
                r"\b(?:React\.\w+|use[A-Z]\w*|createRoot|forwardRef|createElement|memo)\s*\(|<\s*[A-Za-z][\w.:-]*(?:\s|/?>)", code
            ):
                tags.add("react")
    if kind == "SQL_SOURCE":
        for role in _postgres_statement_roles(text):
            tags.update(("postgresql", role))
    if _postgres_used(code, text, imports, path, kind):
        tags.add("postgresql")
    if "springboot" in tags:
        tags.add("springboot_code")
    return sorted(tags)
