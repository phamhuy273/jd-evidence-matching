import pytest

from engine.application.evidence.evidence_signals import chunk_evidence_tags
from engine.chunking.core.enterprise import enterprise_chunks


def matches(path, source, language, tag):
    return [part["chunk_content"] for part in enterprise_chunks(path, source, language)
            if tag in chunk_evidence_tags(part)]


@pytest.mark.parametrize(("lib", "setup", "operation", "tag"), [
    ("import {createPool as open} from 'mysql2/promise';", "const db = open(options);",
     "db.execute('SELECT 1')", "mysql"),
    ("import mysql from 'mysql2';", "const db = mysql.createPool(options);", "db.query('SELECT 1')", "mysql"),
    ("const {createConnection} = require('mysql');", "const db = createConnection(options);",
     "db.query('SELECT 1')", "mysql"),
    ("import {createConnection} from 'mysql2/promise';", "const db = await createConnection(options);",
     "db.execute('SELECT 1')", "mysql"),
    ("import {createClient as open} from 'redis';", "const db = open();", "db.set('a','b')", "redis"),
    ("import Redis from 'ioredis';", "const db = new Redis();", "db.get('k')", "redis"),
    ("const {Redis: Cache} = require('ioredis');", "const db = new Cache();", "db.publish('k','v')", "redis"),
])
def test_bound_js_operation_has_its_own_witness(lib, setup, operation, tag):
    code = f"{lib}\n{setup}\nexport function run() {{ return {operation}; }}\nexport function other() {{return 0;}}"
    result = matches("src/db.ts", code, "typescript", tag)
    assert any(operation in hit for hit in result)
    assert all("function other" not in hit for hit in result)


@pytest.mark.parametrize(("code", "tag"), [
    ("import Redis from 'ioredis';\nexport function run(local: Map<string,string>) { return local.get('v'); }", "redis"),
    ("import {createClient} from 'redis';\nexport function fn(createClient: Function) { return createClient(); }", "redis"),
    ("import type {createPool} from 'mysql2';\nexport function run() { return createPool({}); }", "mysql"),
    ("import {createPool} from 'mariadb';\nexport function run() { return createPool({}); }", "mysql"),
    ("import {createPool} from './mysql2';\nexport function run() { return createPool({}); }", "mysql"),
    ("export function run() { return 'new Redis().get(key)'; }", "redis"),
])
def test_unbound_js_operations_have_no_database_label(code, tag):
    assert not matches("db.ts", code, "typescript", tag)


@pytest.mark.parametrize(("lib", "decl", "operation", "tag"), [
    ("import org.springframework.data.redis.core.StringRedisTemplate;", "StringRedisTemplate cache;",
     "cache.opsForValue().get(key)", "redis"),
    ("import org.springframework.data.redis.core.RedisTemplate;", "RedisTemplate<String,User> cache;",
     "this.cache.opsForValue().set(key, user)", "redis"),
    ("import redis.clients.jedis.JedisPool;", "JedisPool pool;", "pool.getResource().hget(key, f)", "redis"),
    ("import redis.clients.jedis.Jedis;", "", "new Jedis(host).set(key,value)", "redis"),
    ("import io.lettuce.core.RedisClient;", "RedisClient cache;", "cache.connect().sync().get(key)", "redis"),
    ("import java.sql.DriverManager;", "", 'DriverManager.getConnection("jdbc:mysql://db/shop")', "mysql"),
    ("import java.sql.*;", "", 'DriverManager.getConnection("jdbc:mysql://db/shop")', "mysql"),
    ("import com.mysql.cj.jdbc.MysqlDataSource;", "MysqlDataSource db;", "db.getConnection()", "mysql"),
])
def test_scoped_java_operation_has_its_own_witness(lib, decl, operation, tag):
    code = f"{lib}\nclass Store {{\n {decl}\n Object run() {{ return {operation}; }}\n String docs() {{ return \"Redis MySQL\"; }}\n}}"
    result = matches("Store.java", code, "java", tag)
    assert any(operation in hit for hit in result)
    assert all("String docs()" not in hit for hit in result)


@pytest.mark.parametrize(("code", "tag"), [
    ("import org.springframework.data.redis.core.StringRedisTemplate;\n"
     "class Cache { StringRedisTemplate store; Object read(Map store) { return store.get(key); } }", "redis"),
    ("import redis.clients.jedis.Jedis;\nclass Store { Object run(Map map) { return map.get(key); } }", "redis"),
    ("import com.example.Jedis;\nclass Cache { Jedis store; Object run() { return store.get(key); } }", "redis"),
    ("import java.sql.DriverManager;\nclass DB { Object run() { return DriverManager.getConnection(\"jdbc:mariadb://host/db\"); } }", "mysql"),
    ("class DB { Object docs() { return \"jdbc:mysql://localhost/shop\"; } }", "mysql"),
    ("import com.company.DriverManager;\nclass DB { Object run() { return DriverManager.getConnection(\"jdbc:mysql://host/db\"); } }", "mysql"),
])
def test_java_lookalikes_have_no_database_label(code, tag):
    assert not matches("Store.java", code, "java", tag)


@pytest.mark.parametrize(("source", "expected", "tag"), [
    ("spring.datasource.url=jdbc:mysql://private:secret@private-host/db", "spring.datasource.url=jdbc:mysql:", "mysql"),
    ("spring.data.redis.url=rediss://private:secret@private-host", "spring.data.redis.url=rediss://", "redis"),
    ("spring.redis.host=private-host", "spring.redis.host", "redis"),
])
def test_spring_database_config_citation_omits_private_values(source, expected, tag):
    assert matches("application.properties", source, "spring_properties", tag) == [expected]


@pytest.mark.parametrize(("source", "tag"), [
    ("spring.datasource.url=jdbc:mariadb://host/db", "mysql"),
    ("spring.datasource.url=\u0024{DB_URL}", "mysql"),
    ("spring.data.redis.password=secret", "redis"),
])
def test_unrelated_or_unresolved_properties(source, tag):
    assert not matches("application.properties", source, "spring_properties", tag)


@pytest.mark.parametrize(("path", "lang", "source", "expected"), [
    ("Dockerfile", "dockerfile", "FROM --platform=linux/amd64 docker.io/library/mysql:8", {"mysql"}),
    ("Dockerfile", "dockerfile", "FROM redis:7-alpine", {"redis"}),
    ("compose.yml", "compose", "services:\n  db:\n    image: mysql:8\n  cache:\n    image: redis:7-alpine", {"redis","mysql"}),
    ("compose.yml", "compose", "services:\n  db:\n    image: mariadb:11\n    environment:\n      image: redis:7", set()),
    ("compose.yml", "compose", "services:\n  app:\n    image: org/mysql-app:1\n    command: |\n      image: redis", set()),
])
def test_deployment_images(path, lang, source, expected):
    assert {name for name in ("mysql", "redis") if matches(path, source, lang, name)} == expected


def test_only_service_image_is_cited_in_long_compose_file():
    source = ("services:\n  cache:\n    environment:\n" +
              "".join(f"      FIELD_{n}: private_value\n" for n in range(700)) +
              "    image: 'redis:7' # private note\n  database:\n    image: mysql:8\n"
              "    environment:\n      MYSQL_PASSWORD: private_secret\n")
    assert matches("compose.yaml", source, "compose", "redis") == ["image: 'redis:7'"]
    assert matches("compose.yaml", source, "compose", "mysql") == ["image: mysql:8"]


def test_invalid_reference_containing_credentials_is_not_cited_as_an_image():
    source = "services:\n  cache:\n    image: redis://private_user:private_secret@example.org/"
    assert not matches("compose.yaml", source, "compose", "redis")
