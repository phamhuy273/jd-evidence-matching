import pytest

from engine.application.evidence.evidence_scope import required_tags
from engine.application.evidence.evidence_signals import chunk_evidence_tags


def signals(path, text, *imports, kind="AST_METHOD"):
    return chunk_evidence_tags(dict(file_path=path, chunk_content=text, source_imports=imports, chunk_type=kind))


@pytest.mark.parametrize(("tag", "path", "code", "imports", "kind"), [
    ("junit", "src/CounterTest.java", "@Test void adds() { assertEquals(4, add(2,2)); }",
     ("import org.junit.jupiter.api.Test;",), "AST_METHOD"),
    ("springboot", "src/Main.java", "public static void main(String[] args) { SpringApplication.run(Main.class,args); }",
     ("import org.springframework.boot.SpringApplication;",), "AST_METHOD"),
    ("jpa", "src/Book.java", "@Entity public class Book", ("import jakarta.persistence.Entity;",), "AST_CLASS_HEADER"),
    ("jpa", "src/Books.java", "interface Books extends JpaRepository<Book, Long> {}",
     ("import org.springframework.data.jpa.repository.JpaRepository;",), "AST_INTERFACE"),
    ("mockmvc", "src/Test.java", "mockMvc.perform(get(\"/users\")).andExpect(status().isOk());",
     ("import org.springframework.test.web.servlet.MockMvc;",), "AST_METHOD"),
    ("fastapi", "api.py", "@router.get('/health')\ndef health(): return {'ok': True}",
     ("from fastapi import APIRouter",), "AST_FUNCTION"),
    ("postgresql", "db.ts", "export const db = new Pool({ connectionString });",
     ("import { Pool } from 'pg';",), "AST_DECLARATION"),
    ("postgresql", "db.py", "def connect_to_db(): return psycopg.connect(url)", ("import psycopg",), "AST_FUNCTION"),
    ("postgresql", "models.py", "payload = mapped_column(JSONB)",
     ("from sqlalchemy.dialects.postgresql import JSONB",), "PYTHON_MODULE"),
    ("postgresql", "db.py", "db = create_engine('postgresql+psycopg://localhost/db')", (), "PYTHON_MODULE"),
    ("postgresql", "db/create.sql", "CREATE EXTENSION IF NOT EXISTS pgcrypto;", (), "SQL_SOURCE"),
    ("docker", "backend/Dockerfile", "FROM python:3.11\nCOPY . /app", (), "CONFIG_DOCKERFILE"),
    ("postgresql", "deploy/compose.yml", 'services:\n  db:\n    image: "postgres:16-alpine"', (), "CONFIG_COMPOSE"),
    ("postgresql", "docker-compose.yml", "services:\n  db:\n    image: pgvector/pgvector:pg17", (), "CONFIG_COMPOSE"),
    ("react", "ui/Editor.tsx", "export function Editor() { const [v] = useState(''); return <pre>{v}</pre>; }",
     ("import {useState} from 'react';",), "AST_FUNCTION"),
])
def test_matching_construct_visible_in_the_citation(tag, path, code, imports, kind):
    assert tag in signals(path, code, *imports, kind=kind)


@pytest.mark.parametrize(("tag", "path", "code", "imports", "kind"), [
    ("java", "ui/types.ts", "export type Java = { source: string }", (), "AST_TYPES"),
    ("java", "Empty.java", "// class Example {} /* just a comment */", (), "LINE_FALLBACK"),
    ("junit", "CounterTest.java", "@Test void adds() { assertEquals(4, add(2,2)); }",
     ("import org.testng.annotations.Test;",), "AST_METHOD"),
    ("junit", "CounterTest.java", 'String s() { return "@Test"; } // @Test', ("import org.junit.Test;",), "AST_METHOD"),
    ("springboot", "Product.java", "public String name() { return name; }",
     ("import org.springframework.boot.SpringApplication;",), "AST_METHOD"),
    ("jpa", "Book.java", "public String id() { return id; }", ("import jakarta.persistence.Entity;",), "AST_METHOD"),
    ("fastapi", "routes.py", "@router.get('/health')\ndef health(): return 'ok'", ("from flask import Blueprint",), "AST_FUNCTION"),
    ("fastapi", "ui/api.ts", "export const health = () => fetch('/api/health');", (), "AST_FUNCTION"),
    ("fastapi", "api.py", 'def doc():\n    """Depends(some_service)"""\n    return 3',
     ("from fastapi import Depends",), "AST_FUNCTION"),
    ("docker", "ui/help.tsx", "const tip = 'FROM alpine'; // docker compose up", (), "AST_FUNCTION"),
    ("postgresql", "ui/Card.tsx", 'const title = "psycopg.connect(url)"; // CREATE EXTENSION xyz', (), "AST_TYPES"),
    ("postgresql", "setup.sql", "-- create extension pgcrypto\nCREATE TABLE widgets(id integer);", (), "SQL_SOURCE"),
    ("postgresql", "models.py", "payload = mapped_column(JSONB)", ("from myapp import JSONB",), "PYTHON_MODULE"),
    ("postgresql", "models.py", "from sqlalchemy.dialects.postgresql import (\n    UUID as PG_UUID,\n)",
     ("from sqlalchemy.dialects.postgresql import UUID as PG_UUID",), "PYTHON_MODULE"),
    ("postgresql", "db.py", 'db = connect(url) # connect("postgresql://localhost/db")', (), "PYTHON_MODULE"),
    ("docker", "README.md", "FROM alpine\nRUN echo hi", (), "PROJECT_CONTEXT"),
    ("react", "utils.ts", "export function add(a,b) { return a+b; }", ("import React from 'react';",), "AST_FUNCTION"),
])
def test_labels_comments_imports_or_other_stacks_do_not_prove_the_skill(tag, path, code, imports, kind):
    assert tag not in signals(path, code, *imports, kind=kind)


def test_skill_resolves_direct_technology_and_unknown_language_is_not_unrestricted():
    assert required_tags("FastAPI (Python)") == ("fastapi",)
    assert required_tags("JPA/Hibernate") == ("jpa",)
    assert required_tags("JUnit 5") == ("junit",)
    assert required_tags("Haskell", "LANGUAGE") == ()
    assert required_tags("Apache Kafka", "TOOL") == ()
    assert required_tags("MongoDB", "DATABASE") == ()
    assert required_tags("REST API", "FRAMEWORK") == ("rest_server", "rest_client")
    assert required_tags("JWT", "LIBRARY") == ("jwt",)
    assert required_tags("Messaging", "OTHER") is None
    assert required_tags("UnknownProduct", "OTHER") == ()

@pytest.mark.parametrize(("context", "expected"), [
    ("Build HTTP REST APIs in Java using Spring Boot and write integration tests", ("rest_server",)),
    ("Xây dựng REST API phía backend: triển khai endpoint truy vấn đề tài.", ("rest_server",)),
    ("Tích hợp và gọi REST API bên thứ ba.", ("rest_client",)),
    ("Use REST APIs.", ("rest_server", "rest_client")),
    ("Build REST APIs and consume external REST APIs.", ("rest_server", "rest_client")),
])
def test_rest_role_from_actual_jd_action(context, expected):
    assert required_tags("REST API", "OTHER", context) == expected


@pytest.mark.parametrize(("path", "code", "imports", "kind", "expected", "absent"), [
    ("View.html", '<!doctype html><form th:action="@{/save}"></form>', (), "HTML_TEMPLATE",
     {"html","thymeleaf"}, set()),
    ("View.HTM", '<!-- <form th:action="@{/save}"> --> <p>Thymeleaf</p>', (), "HTML_TEMPLATE",
     {"html"}, {"thymeleaf"}),
    ("View.html", '<html xmlns:th="http://www.thymeleaf.org"></html>', (), "HTML_TEMPLATE", {"html"}, {"thymeleaf"}),
    ("View.htm", '<!-- <div th:text="dummy"></div> -->HTML', (), "HTML_TEMPLATE", set(), {"html","thymeleaf"}),
    ("Security.java", 'public String name() { return "<div th:text=abc>"; }', (), "AST_METHOD",
     {"java"}, {"html","thymeleaf"}),
    ("Todo.java", '@GetMapping("/todos") @ResponseBody public List<Todo> todos() { return todos; }',
     ("import org.springframework.web.bind.annotation.GetMapping;", "import org.springframework.web.bind.annotation.ResponseBody;"),
     "AST_METHOD", {"rest_server"}, {"rest_client"}),
    ("Web.java", '@GetMapping("/") public String home() { return "home"; }',
     ("import org.springframework.web.bind.annotation.GetMapping;",), "AST_METHOD", set(), {"rest_server"}),
    ("api.py", "@router.get('/books')\ndef books(): return rows", ("from fastapi import APIRouter",),
     "AST_FUNCTION", {"rest_server"}, {"rest_client"}),
    ("frontend/api.ts", "export async function read() { return (await fetch('/api/users')).json(); }", (),
     "AST_FUNCTION", {"rest_client"}, {"rest_server"}),
    ("frontend/asset.ts", "export async function read() { return fetch('/logo.png'); }", (),
     "AST_FUNCTION", set(), {"rest_client","rest_server"}),
    ("frontend/tests/asset.spec.ts", "await fetch('/api/users');", (), "AST_FUNCTION", set(), {"rest_client","rest_server"}),
    ("views.py", "def load(): return page.get_by_text('REST API')", (), "AST_FUNCTION", set(), {"rest_server","rest_client"}),
    ("models.py", "id = mapped_column(PG_UUID(as_uuid=True))", ("from sqlalchemy.dialects.postgresql import UUID as PG_UUID",),
     "PYTHON_MODULE", {"postgresql"}, set()),
    ("history.py", "def review(id: UUID): return db.select(id)", ("from uuid import UUID", "from sqlalchemy.dialects.postgresql import insert as pg_insert"),
     "AST_FUNCTION", set(), {"postgresql"}),
    ("JwtService.java", "return Jwts.parserBuilder().setSigningKey(key).build().parseClaimsJws(token);",
     ("import io.jsonwebtoken.Jwts;",), "AST_METHOD", {"jwt", "jwt_verify"}, {"jwt_sign"}),
    ("JwtService.java", "return Jwts.builder().subject(sub).signWith(key).compact();",
     ("import io.jsonwebtoken.Jwts;",), "AST_METHOD", {"jwt", "jwt_sign"}, {"jwt_verify"}),
    ("src/test/java/JwtServiceTest.java", "return Jwts.builder().subject(sub).signWith(key).compact();",
     ("import io.jsonwebtoken.Jwts;",), "AST_METHOD", {"jwt", "jwt_test_sign"}, {"jwt_sign"}),
    ("auth.py", "return jwt.decode(token, key, algorithms=['HS256'])", ("from jose import jwt",),
     "AST_FUNCTION", {"jwt"}, set()),
    ("auth.ts", "const payload = await jwtVerify(token, key);", ("import {jwtVerify} from 'jose';",),
     "AST_FUNCTION", {"jwt"}, set()),
    ("api.ts", """headers = {Authorization: 'Bearer ' + token}; // jwt.verify(token)""", (),
     "AST_FUNCTION", set(), {"jwt"}),
])
def test_template_rest_jwt_and_postgres_claims(path, code, imports, kind, expected, absent):
    actual = set(signals(path, code, *imports, kind=kind))
    assert expected <= actual
    assert actual.isdisjoint(absent)
