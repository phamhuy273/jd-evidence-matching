import pytest

from engine.application.evidence.evidence_signals import chunk_evidence_tags
from engine.chunking.core.enterprise import enterprise_chunks
from engine.infrastructure.github import _classify_file


def hits(source, tag, path="src/users.ts", language="typescript"):
    return [c["chunk_content"] for c in enterprise_chunks(path, source, language) if tag in chunk_evidence_tags(c)]


@pytest.mark.parametrize("source", [
    "import { createServer as serve } from 'node:http';\nexport function start() { return serve(handler); }",
    "const fs = require('fs/promises');\nexport function read(name) { return fs.readFile(name); }",
    "import * as net from 'node:net';\nexport function connect() { return net.createConnection(options); }",
    "import http from 'http';\nexport function start() { return http.createServer(fn); }",
])
def test_node_runtime_requires_bound_builtin_use(source):
    assert hits(source, "nodejs")


@pytest.mark.parametrize("path,source", [
    ("frontend/src/app.ts", "export const state = { version: process.env.NODE_ENV };"),
    ("src/client.ts", "'use client';\nimport {createServer} from 'node:http';\nexport function start() { return createServer(); }"),
    ("scripts/build.ts", "import fs from 'node:fs';\nexport function build() { return fs.readFileSync('template'); }"),
    ("vite.config.ts", "import fs from 'node:fs';\nexport function build() { return fs.readFileSync('template'); }"),
    ("src/a.ts", "import * as http from 'node:http';\nexport function mock(http: Fake) { return http.createServer(); }"),
    ("src/a.ts", "import * as http from './http';\nexport function mock() { return http.createServer(); }"),
    ("src/a.ts", "import * as http from 'node:http';\nexport const comment = 'http.createServer()';"),
])
def test_no_node_backend_evidence_from_frontend_build_or_unrelated_name(path, source):
    assert not hits(source, "nodejs", path)


@pytest.mark.parametrize("source,tag,decisive", [
    ("import { Entity as Table } from 'typeorm';\n@Table() export class Account {}", "typeorm", "@Table()"),
    ("import { Column } from 'typeorm';\nexport class Account {\n @Column() name: string;\n}", "typeorm", "@Column()"),
    ("import { Repository as Rows } from 'typeorm';\nexport class Store {\n constructor(private rows: Rows<Account>) {}\n"
     " load() { return this.rows.find(); }\n}", "typeorm", "this.rows.find("),
    ("import { DataSource as DB } from 'typeorm';\nconst db = new DB(options);\n"
     "export function find() { return db.getRepository(Account).findBy({}); }", "typeorm", "getRepository"),
    ("import { DataSource as DB } from 'typeorm';\nexport const db = new DB({ type: 'mysql' });", "mysql", "'mysql'"),
    ("import { TypeOrmModule as DB } from '@nestjs/typeorm';\nexport const cfg = DB.forRootAsync("
     "{useFactory: () => ({type: 'mysql'})});", "mysql", "'mysql'"),
    ("import { TypeOrmModule } from '@nestjs/typeorm';\nexport const users = TypeOrmModule.forFeature([User]);",
     "typeorm", "forFeature"),
    ("import { PrismaClient as ORM } from '@prisma/client';\nconst db = new ORM();\n"
     "export function add(input) { return db.user.create({data:input}); }", "prisma", "db.user.create("),
    ("import { PrismaBetterSqlite3 as Adapter } from '@prisma/adapter-better-sqlite3';\n"
     "export const adapter = new Adapter(options);", "prisma", "new Adapter"),
    ("import { PrismaClient } from '@prisma/client';\nexport class Database extends PrismaClient {\n"
     " list() { return this.user.findMany(); }\n}", "prisma", "this.user.findMany("),
    ("import * as lib from '@prisma/client';\nexport class Store {\n constructor(private db: lib.PrismaClient) {}\n"
     " save(ops) { return this.db.$transaction(ops); }\n}", "prisma", "this.db.$transaction("),
])
def test_orm_technical_witness_at_the_call_or_mapping(source, tag, decisive):
    assert any(decisive in snippet for snippet in hits(source, tag))


@pytest.mark.parametrize("source,tag", [
    ("import {Entity} from './local';\n@Entity() export class User {}", "typeorm"),
    ("import {Entity} from 'typeorm';\nexport const text = 'Entity()';", "typeorm"),
    ("import {Repository} from 'typeorm';\nexport function demo(db: Cache){return db.findBy({});}", "typeorm"),
    ("import {PrismaClient} from '@prisma/client';\nexport function stub(db: Store){return db.user.findMany();}", "prisma"),
    ("import {PrismaClient} from './custom';\nexport const db=new PrismaClient();", "prisma"),
    ("import {DataSource} from 'typeorm';\nexport const db = new DataSource({type:'mariadb'});", "mysql"),
    ("import {TypeOrmModule} from '@nestjs/typeorm';\nexport const db=TypeOrmModule.forRoot({type:'mysql',...other});", "mysql"),
])
def test_wrong_or_ambiguous_use(source, tag):
    assert not hits(source, tag)


def test_prisma_subclass_shadow_and_generated_bindings():
    source = """import { PrismaClient } from '@prisma/client';
export class Database extends PrismaClient {
  user = new LocalStore();
  list() { return this.user.findMany(); }
}"""
    assert not any("list()" in snippet for snippet in hits(source, "prisma"))
    assert not hits(source, "prisma", "src/generated/prisma/index.ts")


def test_prisma_schema_is_admitted_and_cites_only_model_and_driver():
    path = "packages/backend/prisma/schema.prisma"
    assert _classify_file(path.split("/"), True) == ("prisma_schema", None)
    example = """// datasource fake { provider = "postgresql" }
generator client { provider = "prisma-client" }
datasource db {
  provider = "mysql"
  url = env("DATABASE_URL")
}
model User {
  id Int @id
}
"""
    assert set(hits(example, "prisma", path, "prisma_schema")) == {
        'provider = "prisma-client"', 'provider = "mysql"', "model User {\n  id Int"}
    assert hits(example, "mysql", path, "prisma_schema") == ['provider = "mysql"']
    assert not hits(example, "postgresql", path, "prisma_schema")
    assert not hits(example, "prisma", "generated/schema.prisma", "prisma_schema")
    assert not hits('generator client { provider = "mysql" }', "mysql", path, "prisma_schema")
    assert not hits('datasource broken { provider = "mysql"', "prisma", path, "prisma_schema")


def test_docker_runtime_uses_final_stage_effective_cmd():
    directive = 'CMD ["node", "dist/main.js"]'
    builder = f"FROM node AS build\n{directive}\n"
    assert not hits(builder + 'FROM nginx\nCMD ["nginx"]', "nodejs", "Dockerfile", "dockerfile")
    assert not hits(builder + 'CMD ["npm", "test"]', "nodejs", "Dockerfile", "dockerfile")
    assert not hits(builder + 'ENTRYPOINT ["wrap"]', "nodejs", "Dockerfile", "dockerfile")
    assert not hits('FROM node\nCMD ["node", "scripts/build.js"]', "nodejs", "Dockerfile", "dockerfile")
    parts = hits("FROM node\n" + "RUN echo ok\n" * 550 + directive, "nodejs", "Dockerfile", "dockerfile")
    assert parts and all(directive in snippet for snippet in parts)


def test_node_package_cites_effective_production_script_exactly():
    path = "packages/server/package.json"
    assert _classify_file(path.split("/"), True) == ("node_package", None)
    assert _classify_file(path.split("/"), False)[0] is None
    source = """{"metadata":{"scripts":{"start":"node example.js"}},"scripts":{
  "test": "node test/runner.js",
  "start:prod": "node dist/main",
  "start": "tsc"
},"extra":"private value"}"""
    chunks = enterprise_chunks(path, source, "node_package")
    assert [(c["start_line"], c["end_line"], c["chunk_content"], chunk_evidence_tags(c)) for c in chunks] == [
        (3, 3, '"start:prod": "node dist/main"', ["nodejs"])]


@pytest.mark.parametrize("source", [
    '{"engines":{"node":">=20"},"dependencies":{"@types/node":"*"}}',
    '{"scripts":{"start":"node scripts/build.js","dev":"node dist/main.js"}}',
    '{"metadata":{"scripts":{"start":"node app.js"}}}',
    '{"scripts":{"start":"node server.js","start":"vite"}}',
    '{"scripts":{"start":"node server.js && echo extra"}}',
    '{"scripts":{"start":"node server.js"}} invalid',
])
def test_package_dependency_build_or_invalid_json_do_not_imply_node_backend(source):
    assert not hits(source, "nodejs", "package.json", "node_package")
