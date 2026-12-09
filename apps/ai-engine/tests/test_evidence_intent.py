import pytest

from engine.application.evidence.evidence_intent import evidence_intent, evidence_role, purpose_tags, role_priority, role_satisfies
from engine.application.evidence.evidence_signals import chunk_evidence_tags
from engine.chunking.core.enterprise import enterprise_chunks


@pytest.mark.parametrize(("name", "clause", "intent"), [
    ("Java", "Tham gia phát triển hệ thống backend sử dụng Java 17 và Spring Boot.", "implementation"),
    ("Spring Boot", "Thành thạo Spring Boot.", "technology"),
    ("Spring Boot", "Khởi động ứng dụng Spring Boot.", "startup"),
    ("Spring Security", "Cấu hình xác thực bằng Spring Security.", "auth_configuration"),
    ("REST API", "Build REST APIs in Java and write integration tests with JUnit.", "implementation"),
    ("JUnit", "Build REST APIs in Java and write integration tests with JUnit.", "testing"),
    ("JPA/Hibernate", "Tối ưu hóa truy vấn MySQL và Hibernate/JPA.", "optimization"),
    ("MySQL", "Connect the application to MySQL.", "connection"),
    ("Redis", "Publish messages to Redis.", "publish"),
    ("Prisma", "Implement user updates with Prisma.", "update"),
    ("TypeORM", "Map database entities with TypeORM.", "mapping"),
    ("Node.js", "Run the application with Node.js.", "startup"),
    ("Node.js", "Implement an HTTP server using Node.js.", "http_server"),
    ("Node.js", "Dùng Node.js để xây dựng máy chủ HTTP.", "http_server"),
    ("Node.js", "Use Node.js to make outgoing HTTP requests.", "http_client"),
    ("MockMvc", "Kiểm thử quyền truy cập với MockMvc.", "security_test"),
    ("JUnit", "Write JUnit tests to verify authentication.", "security_test"),
    ("PostgreSQL", "Implement idempotent inserts in PostgreSQL using ON CONFLICT.", "idempotent_insert"),
    ("PostgreSQL", "Chèn bản ghi PostgreSQL và bỏ qua các khóa trùng.", "idempotent_insert"),
    ("PostgreSQL", "Map PostgreSQL table columns to JSONB.", "jsonb_mapping"),
    ("PostgreSQL", "Ánh xạ các cột PostgreSQL sang kiểu JSONB.", "jsonb_mapping"),
    ("PostgreSQL", "Implement application writes of JSONB records with PostgreSQL.", "jsonb_write"),
    ("Thymeleaf", "Implement a login form using Thymeleaf.", "login_form"),
    ("HTML", "Build a login form using HTML.", "login_form"),
    ("Thymeleaf", "Dùng Thymeleaf xây dựng biểu mẫu đăng nhập.", "login_form"),
    ("JWT", "Phát hành token JWT cho người dùng.", "implementation"),
    ("JWT", "Cấu hình xác thực và phân quyền bằng Spring Security kết hợp phát hành và xác minh token JWT.", "implementation"),
    ("JWT", "Cấu hình JWT cho các dịch vụ.", "configuration"),
    ("JWT", "Sign JWTs for integration tests.", "testing"),
    ("NestJS", "Build REST endpoints with NestJS.", "http_server"),
    ("NestJS", "Phát triển hệ thống backend bằng NestJS.", "implementation"),
    ("NestJS", "Cấu hình module bằng NestJS.", "configuration"),
    ("NestJS", "Use NestJS to make outgoing HTTP requests.", "http_client"),
])
def test_jd_intents(name, clause, intent):
    assert evidence_intent(name, "", clause) == intent


def roles(path, language, source, skill, intent, tag):
    result = []
    for chunk in enterprise_chunks(path, source, language):
        tags = chunk_evidence_tags(chunk)
        if tag in tags:
            result.append((chunk["chunk_content"], evidence_role(skill, path, chunk["chunk_type"],
                                                                 chunk["chunk_content"], tags, intent=intent)))
    return result


def test_separate_source_operations_for_redis():
    source = """import {createClient} from 'redis';
const redis = createClient();
function writeKey() { return redis.set('status', 'ok'); }
function announce() { return redis.publish('status', 'ok'); }
function fake() { return new Map().get('publish'); }"""
    found = roles("src/app.ts", "typescript", source, "Redis", "publish", "redis")
    assert any("announce()" in snippet and role == "publish" for snippet, role in found)
    assert any("writeKey()" in snippet and role == "implementation" for snippet, role in found)
    assert not any("fake()" in snippet and role == "publish" for snippet, role in found)
    assert role_priority("publish", "publish") > role_priority("publish", "implementation")
    assert not role_satisfies("publish", "implementation")


def test_orm_operation_in_application_vs_seed_and_unrelated_symbol():
    source = """import { PrismaService as Client } from 'nestjs-prisma';
class Users {
  constructor(private readonly db: Client) {}
  change(id: string) { return this.db.user.update({where:{id},data:{}}); }
  list() { return this.db.user.findMany(); }
}
function decoy(db: Local) { return db.user.update({}); }"""
    hits = roles("src/users.service.ts", "typescript", source, "Prisma", "update", "prisma")
    assert any("change(" in snippet and role == "update" for snippet, role in hits)
    assert any("list()" in snippet and role == "read" for snippet, role in hits)
    assert not any("decoy" in snippet for snippet, _ in hits)
    assert {r for _, r in roles("prisma/seed.ts", "typescript", source, "Prisma", "update", "prisma")} == {"auxiliary"}
    assert not roles("src/app.ts", "typescript", source.replace("nestjs-prisma", "./own"), "Prisma", "update", "prisma")
    assert purpose_tags("Prisma", "update") == ("role_prisma_update",)
    assert not role_satisfies("update", "create")


def test_configuration_and_model_or_optimization_are_distinct():
    statement = 'model User {\n  id Int @id\n  password String @default("private")\n}'
    hits = roles("prisma/schema.prisma", "prisma_schema", statement, "Prisma", "mapping", "prisma")
    assert hits == [("model User {\n  id Int", "mapping")]
    assert not role_satisfies("optimization", "mapping")
    assert not role_satisfies("implementation", "configuration")
    assert not role_satisfies("update", "mapping")
    assert evidence_role("MySQL", "compose.yml", "CONFIG_DATABASE_IMAGE", "image: mysql", ["mysql"]) == "configuration"
    assert evidence_role("PostgreSQL", "src/main/resources/application.yml", "CONFIG_SPRING_YAML",
                         "url: jdbc:postgresql:", ["springboot", "spring", "postgresql"]) == "connection"
    assert evidence_role("Spring Boot", "src/main/resources/application.yml", "CONFIG_SPRING_YAML",
                         "ddl-auto: validate", ["springboot", "spring"]) == "configuration"
    assert evidence_role("Spring Boot", "application-test.yml", "CONFIG_SPRING_YAML",
                         "ddl-auto: validate", ["springboot", "spring"]) == "auxiliary"
    assert evidence_role("Node.js", "package.json", "CONFIG_NODE_PACKAGE", '"start": "node index.js"', ["nodejs"]) == "startup"
    assert evidence_role("JPA/Hibernate", "Repo.java", "AST_INTERFACE", "Optional<User> findByEmail(String email);",
                         ["jpa"]) == "query_definition"
    assert evidence_role("JPA/Hibernate", "src/main/java/OrderRepo.java", "AST_METHOD",
                         '@Query("SELECT o FROM Order o") List<Order> active();',
                         ["jpa", "springdata", "role_jpa_query"]) == "query_definition"
    assert not role_satisfies("optimization", "query_definition")


def test_real_test_assertions_in_a_method_outrank_empty_test_and_setup():
    def classify(body):
        return evidence_role("JUnit", "src/test/AppTest.java", "AST_METHOD", body, ["junit"])
    assert classify('@Test void empty() { String message = "assertTrue(true)"; }') == "declaration"
    assert classify("@Test void valid() { assertEquals(3, service.count()); }") == "test"
    assert role_satisfies("testing", "test")
    assert role_priority("testing", "test") > role_priority("testing", "declaration")


@pytest.mark.parametrize(("module", "method", "expected"), [
    ("node:http", "createServer", "http_server"), ("https", "createServer", "http_server"),
    ("node:http2", "createSecureServer", "http_server"), ("node:http", "get", "http_client"),
    ("http2", "connect", "http_client"), ("node:net", "createServer", "implementation"),
    ("fs/promises", "readFile", "implementation"),
])
def test_http_server_requires_actual_node_http_server_api(module, method, expected):
    source = f"import {{ {method} as action }} from '{module}';\nfunction work() {{ return action(); }}"
    hits = roles("src/server.ts", "typescript", source, "Node.js", "http_server", "nodejs")
    assert [role for _, role in hits] == [expected]
    assert role_satisfies("http_server", expected) == (expected == "http_server")
    assert role_satisfies("http_client", expected) == (expected == "http_client")


@pytest.mark.parametrize(("assertions", "expected"), [
    ("andExpect(status().isOk())", "test"),
    ("andExpect(status().isUnauthorized())", "security_test"),
    ("andExpect(unauthenticated())", "security_test"),
    ('andExpect(status().is3xxRedirection()).andExpect(redirectedUrl("/login"))', "security_test"),
    ('andExpect(status().is3xxRedirection()).andExpect(redirectedUrl("/hello"))', "test"),
    ('andExpect(status().isOk()); /* .andExpect(authenticated()) */', "test"),
    ('andExpect(status().isOk()); unrelated.andExpect(unauthenticated())', "test"),
])
def test_authorization_test_needs_an_access_assertion(assertions, expected):
    method = '@Test void test() { mockMvc.perform(get("/hello")).' + assertions + "; }"
    actual = evidence_role("MockMvc", "src/test/AppTest.java", "AST_METHOD", method, ["mockmvc"])
    assert expected == actual
    assert role_satisfies("security_test", actual) == (expected == "security_test")
    assert role_satisfies("testing", actual)
    assert evidence_role("JUnit", "src/test/AppTest.java", "AST_METHOD", method, ["mockmvc", "junit"]) == expected


def test_security_configuration_needs_a_bound_security_rule():
    def role(rule):
        method = f'SecurityFilterChain configure(HttpSecurity http) {{ {rule}; return http.build(); }}'
        return evidence_role("Spring Security", "WebSecurity.java", "AST_METHOD", method, ["springsecurity"])
    assert role("http.authorizeHttpRequests(x -> x.anyRequest().authenticated())") == "auth_configuration"
    assert role("http.csrf(x -> x.disable())") == "configuration"
    assert role_satisfies("configuration", "auth_configuration")


@pytest.mark.parametrize(("dialect", "operation", "expected"), [
    ("postgresql", "pg_insert(Turn).values(id=key).on_conflict_do_nothing(index_elements=[Turn.id])", True),
    ("postgresql", "pg_insert(Turn).on_conflict_do_nothing().returning(Turn.id)", True),
    ("sqlite", "pg_insert(Turn).values(id=key).on_conflict_do_nothing()", False),
    ("postgresql", "pg_insert(Turn).on_conflict_do_update(index_elements=[Turn.id], set_={})", False),
    ("postgresql", "other.on_conflict_do_nothing(pg_insert(Turn))", False),
    ("postgresql", "pg_insert(Turn).values(note='on_conflict_do_nothing')", False),
])
def test_conflict_handling_must_be_on_the_postgres_insert(dialect, operation, expected):
    source = f"from sqlalchemy.dialects.{dialect} import insert as pg_insert\ndef build(key):\n    return {operation}"
    hits = roles("app/store.py", "python", source, "PostgreSQL", "idempotent_insert", "postgresql")
    assert any(role == "idempotent_insert" for _, role in hits) == expected
    shadowed = source.replace("def build(key):", "def build(key, pg_insert):")
    assert not any(role == "idempotent_insert" for _, role in
                   roles("app/store.py", "python", shadowed, "PostgreSQL", "idempotent_insert", "postgresql"))


@pytest.mark.parametrize(("sql", "expected"), [
    ("INSERT INTO t (id, body) VALUES (1, '{}'::jsonb) ON CONFLICT (id) DO NOTHING;", True),
    ("INSERT INTO t VALUES (1) ON CONFLICT (id) DO NOTHING;", False),
    ("INSERT INTO t VALUES ('{}'::jsonb) /* ON CONFLICT DO NOTHING */;", False),
    ("INSERT INTO t VALUES ('{}'::jsonb, 'ON CONFLICT DO NOTHING');", False),
    ("INSERT INTO t VALUES ('{}'::jsonb, $$ON CONFLICT DO NOTHING$$);", False),
    ("INSERT INTO t VALUES ('{}'::jsonb) ON CONFLICT (id) DO UPDATE SET n = n+1;", False),
    ("SELECT '{}'::jsonb; INSERT INTO t VALUES (1) ON CONFLICT DO NOTHING;", False),
])
def test_conflict_handling_in_postgres_dialect_sql(sql, expected):
    hits = roles("store.sql", "sql", sql, "PostgreSQL", "idempotent_insert", "postgresql")
    assert any(role == "idempotent_insert" for _, role in hits) == expected


@pytest.mark.parametrize(("form", "expected"), [
    ('<form method="POST" th:action="@{/login}"><input name="password" type="password"></form>', True),
    ('<form data-th-action="@{/auth/sign-in}" method="post"><input type="password" /></form>', True),
    ('<form method="post" th:action="@{/register}"><input type="password"></form>', False),
    ('<form method="get" th:action="@{/login}"><input type="password"></form>', False),
    ('<form method="post" th:action="@{/login}"></form><form><input type="password"></form>', False),
    ('<form method="post" action="/login"><input type="password"><p th:text="${x}"></p></form>', False),
    ('<!-- <form th:action="@{/login}" method="post"><input type="password"></form> -->', False),
])
def test_login_evidence_requires_thymeleaf_post_form_and_password_input(form, expected):
    hits = roles("templates/login.html", "html", form, "Thymeleaf", "login_form", "thymeleaf")
    assert any(role == "login_form" for _, role in hits) == expected


@pytest.mark.parametrize(("form", "expected"), [
    ('<form action="/auth/login" method="post"><input type="password"></form>', True),
    ('<form action="sign-in" method="POST"><input type="password"></form>', True),
    ('<form th:action="@{/login}" method="post"><input type="password"></form>', True),
    ('<form action="/login" th:action="@{/signup}" method="post"><input type="password"></form>', False),
    ('<form action="/login" method="GET"><input type="password"></form>', False),
    ('<form action="/login" method="post"><input type="password" form="other"></form>', False),
    ('<form action="/login" method="post"><input type="password" disabled></form>', False),
    ('<!-- <form action="/login" method="post"><input type="password"></form> -->', False),
])
def test_html_login_form_supports_plain_and_template_actions(form, expected):
    hits = roles("templates/login.html", "html", form, "HTML", "login_form", "html")
    assert any(role == "login_form" for _, role in hits) == expected


@pytest.mark.parametrize(("from_type", "from_column", "expression", "expected"), [
    ("sqlalchemy.dialects.postgresql", "sqlalchemy.orm", "col(J)", True),
    ("sqlalchemy.dialects.postgresql", "sqlalchemy.orm", 'col("details", J())', True),
    ("sqlalchemy.dialects.postgresql", "sqlalchemy.orm", "col(type_=J)", True),
    ("sqlalchemy.dialects.sqlite", "sqlalchemy.orm", "col(J)", False),
    ("sqlalchemy.dialects.postgresql", "unrelated.orm", "col(J)", False),
    ("sqlalchemy.dialects.postgresql", "sqlalchemy.orm", "col(String, default=J)", False),
    ("sqlalchemy.dialects.postgresql", "sqlalchemy.orm", "col(String) # col(J)", False),
    ("sqlalchemy.dialects.postgresql", "sqlalchemy.orm", "db.add(J())", False),
])
def test_jsonb_type_must_be_bound_to_actual_column_api(from_type, from_column, expression, expected):
    source = (f"from {from_type} import JSONB as J\nfrom {from_column} import mapped_column as col\n"
              f"class Row:\n    metadata = {expression}")
    def matching(src):
        return any(role == "jsonb_mapping" for _, role in roles("db/models.py", "python", src, "PostgreSQL",
                                                                "jsonb_mapping", "postgresql"))
    assert matching(source) == expected
    assert not matching(source.replace("class Row:", "def factory(J):"))
    assert not role_satisfies("jsonb_write", "jsonb_mapping")
    assert not role_satisfies("jsonb_write", "idempotent_insert")


def test_sqlalchemy_alembic_postgres_jsonb_column():
    source = ("import sqlalchemy as sa\nfrom sqlalchemy.dialects import postgresql as pg\n"
              'def upgrade():\n    op.add_column("users", sa.Column("details", pg.JSONB(), nullable=False))')
    assert any(role == "jsonb_mapping" for _, role in roles("alembic/migration.py", "python", source,
                                                            "PostgreSQL", "jsonb_mapping", "postgresql"))


@pytest.mark.parametrize(("ddl", "expected"), [
    ("CREATE TABLE t (a int, body pg_catalog.jsonb NOT NULL);", True),
    ('CREATE TABLE t (id bigserial, "order" JSONB DEFAULT \'{}\'::jsonb);', True),
    ("ALTER TABLE t ADD COLUMN IF NOT EXISTS body pg_catalog.jsonb;", True),
    ("CREATE TABLE t (id int, body VARCHAR(32) DEFAULT 'pg_catalog.jsonb');", False),
    ("CREATE TABLE t (id bigserial, JSONB TEXT);", False),
    ("CREATE TABLE t (id bigserial, body JSON);", False),
    ("CREATE TABLE t (id int, body JSONB);", False),
    ("CREATE TABLE t (id bigserial, body TEXT, CHECK (is_valid(id, body ::jsonb)));", False),
    ("INSERT INTO t (body) VALUES ('{}'::jsonb);", False),
])
def test_actual_jsonb_ddl_column_with_dialect_evidence(ddl, expected):
    hits = roles("schema.sql", "sql", ddl, "PostgreSQL", "jsonb_mapping", "postgresql")
    assert any(role == "jsonb_mapping" for _, role in hits) == expected
