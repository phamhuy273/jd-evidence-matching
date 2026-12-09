"""Compare file-level technology decisions on fixed, hand-labeled synthetic TypeScript.

From apps/ai-engine: python -m tests.nestjs_label_benchmark [--gemini]
The opt-in external request contains only the synthetic examples defined below.
"""

import argparse
import json
import math
from time import perf_counter
from unittest.mock import MagicMock, patch

from engine.application.workflows import indexing
from engine.application.evidence.evidence_signals import chunk_evidence_tags
from engine.infrastructure import gemini, ollama


DEFINITIONS = {
    "nestjs": "Uses the real NestJS framework at runtime through an identifiable framework construct.",
    "rest_server": "Defines an HTTP endpoint in a Nest controller; require an HTTP handler, not just the controller.",
    "jwt": "Uses a real JWT library to issue, verify, decode or configure tokens.",
    "rest_client": "Makes an outbound HTTP API call using an identifiable HTTP client.",
    "postgresql": "Configures or accesses a PostgreSQL database in executable code.",
}

# A positive reference is a decisive line of evidence (1-based); 0 means absent.
CASES = [
    ("nestjs", 2, "import { Injectable as Service } from '@nestjs/common';\n@Service() export class Billing {}"),
    ("nestjs", 3, "import { NestFactory } from '@nestjs/core';\nimport { App } from './app';\nexport async function start() { return NestFactory.create(App); }"),
    ("nestjs", 0, "import type { NestApplicationOptions } from '@nestjs/common';\nexport type Options = NestApplicationOptions;"),
    ("nestjs", 0, "import { Module } from './decorators';\n@Module({}) export class NestJSExample {}"),
    ("rest_server", 4, "import { Controller, Get as Read } from '@nestjs/common';\n@Controller('items')\nexport class Items {\n @Read() list() { return []; }\n}"),
    ("rest_server", 4, "import * as api from '@nestjs/common';\n@api.Controller('books')\nexport class Books {\n @api.Head() ping() {}\n}"),
    ("rest_server", 0, "import { Controller } from '@nestjs/common';\nimport { MessagePattern } from '@nestjs/microservices';\n@Controller() export class Tasks {\n @MessagePattern('count') count() { return 1; }\n}"),
    ("rest_server", 0, "import { Injectable } from '@nestjs/common';\nimport { Get } from './cache';\n@Injectable() export class Cache {\n @Get('key') read() { return 1; }\n}"),
    ("jwt", 4, "import { JwtService as Tokens } from '@nestjs/jwt';\nclass Auth {\n constructor(private readonly tokens: Tokens) {}\n issue() { return this.tokens.signAsync({sub: 'demo'}); }\n}"),
    ("jwt", 4, "import { JwtService } from '@nestjs/jwt';\nclass Auth {\n constructor(private readonly tokens: JwtService) {}\n check(v: string) { const s = this.tokens; return s.verify(v); }\n}"),
    ("jwt", 0, "import { SignJWT } from 'jose';\ninterface SignaturePrinter { sign(): string }\nexport function print(jwt: SignaturePrinter) { return jwt.sign(); }"),
    ("jwt", 0, "import { JwtService } from '@nestjs/jwt';\nclass Auth {\n constructor(private readonly tokens: JwtService) {}\n docs() { return 'this.tokens.verify(token)'; }\n}"),
    ("rest_client", 4, "import { HttpService } from '@nestjs/axios';\nclass Stock {\n constructor(private http: HttpService) {}\n load() { return this.http.get('https://example.org/stock'); }\n}"),
    ("rest_client", 4, "import { HttpService as Remote } from '@nestjs/axios';\nclass Catalog {\n constructor(private client: Remote) {}\n load() { return this.client.post('https://example.org/items', {}); }\n}"),
    ("rest_client", 0, "import { HttpService } from '@nestjs/axios';\nclass Cache {\n constructor(private http: Map<string, number>) {}\n read() { return this.http.get('price'); }\n}"),
    ("rest_client", 0, "export function docs() { return 'HttpService.get(url) calls an HTTP API'; }"),
    ("postgresql", 3, "import { Module } from '@nestjs/common';\nimport { TypeOrmModule } from '@nestjs/typeorm';\n@Module({ imports: [TypeOrmModule.forRoot({ type: 'postgres' })] })\nexport class Storage {}"),
    ("postgresql", 3, "import { Module } from '@nestjs/common';\nimport { TypeOrmModule as DB } from '@nestjs/typeorm';\n@Module({imports: [DB.forRoot({type: 'postgres'})]})\nexport class Storage {}"),
    ("postgresql", 0, "import { TypeOrmModule } from '@nestjs/typeorm';\nexport const db = TypeOrmModule.forRoot({type: 'mysql', database: 'postgres'});"),
    ("postgresql", 0, "export const documentation = \"TypeOrmModule.forRoot({type: 'postgres'})\";"),
]


def measure(name, actual):
    expected = [bool(line) for _, line, _ in CASES]
    tp = sum(a and e for a, e in zip(actual, expected, strict=True))
    fp = sum(a and not e for a, e in zip(actual, expected, strict=True))
    fn = sum(not a and e for a, e in zip(actual, expected, strict=True))
    print(name, dict(TP=tp, TN=len(expected) - tp - fp - fn, FP=fp, FN=fn,
                     disagreements=[i for i, (a, e) in enumerate(zip(actual, expected)) if a != e]))


def static_labels():
    # Run the production indexing/annotation path, replacing only archive, DB and embedding I/O.
    files = [dict(file_path=f"src/case{i}.ts", content=code, language="typescript")
             for i, (_, _, code) in enumerate(CASES)]
    chunks = []

    def capture(cur, repo_id, batch, fingerprint):
        chunks.extend(batch)
        return len(batch)

    store = MagicMock()
    store.lock_snapshot.return_value = ("temporary-id", None)
    store.indexed_paths.return_value = set()
    with patch.object(indexing, "postgres", store), patch.object(indexing, "fetch_repo_files", return_value=files), \
            patch.object(indexing, "_embed_and_store", capture), \
            patch.object(indexing.ollama, "embedding_fingerprint", return_value=None):
        indexing.index_snapshot(None, "example", "fixture", "a" * 40, "https://github.com/example/fixture", True)
    result = []
    anchored = 0
    for i, (tag, ref, _) in enumerate(CASES):
        hits = [c for c in chunks if c["file_path"] == files[i]["file_path"] and tag in chunk_evidence_tags(c)]
        result.append(bool(hits))
        anchored += bool(ref and any(c["start_line"] <= ref <= c["end_line"] for c in hits))
    measure("AST", result)
    print("AST positives covering reference line", anchored)


def model_labels():
    records = [dict(id=i, criterion=DEFINITIONS[tag], source=code) for i, (tag, _, code) in enumerate(CASES)]
    prompt = ("Read each independent synthetic TypeScript file. Return one decision per ID in order. "
              "Return the single strongest 1-based source line establishing the criterion. "
              "Return line 0 if absent or uncertain. Comments, quoted code and unused imports are insufficient.\n"
              + json.dumps(records))
    schema = {"type": "array", "items": {"type": "object", "required": ["id", "line"],
              "properties": {"id": {"type": "integer"}, "line": {"type": "integer"}}}}

    def validate(rows):
        if [r["id"] for r in rows] != list(range(len(CASES))):
            raise ValueError("Missing or reordered case")
        lines = [r["line"] for r in rows]
        if not all(type(n) is int and 0 <= n <= len(case[2].splitlines()) for n, case in zip(lines, CASES)):
            raise ValueError("Line outside the source")
        return lines

    t = perf_counter()
    lines = gemini.generate_json(prompt, validate, schema)
    print("Gemini batch seconds", round(perf_counter() - t, 3))
    measure("Gemini", [n > 0 for n in lines])
    print("Gemini positives on reference line", sum(ref > 0 and ref == n for (_, ref, _), n in zip(CASES, lines)))


def dense_labels():
    t = perf_counter()
    queries = dict(zip(DEFINITIONS, ollama.embed(list(DEFINITIONS.values())), strict=True))
    snippets = ollama.embed([code for _, _, code in CASES])
    actual = []
    for (tag, _, _), vector in zip(CASES, snippets, strict=True):
        query = queries[tag]
        similarity = sum(a * b for a, b in zip(vector, query, strict=True)) / (math.hypot(*vector) * math.hypot(*query))
        actual.append(similarity >= 0.35)
    print("BGE batch seconds", round(perf_counter() - t, 3))
    measure("BGE cosine >= 0.35 (retrieval threshold, uncalibrated for classification)", actual)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gemini", action="store_true", help="Send only these synthetic cases to the configured Gemini API")
    args = parser.parse_args()
    static_labels()
    dense_labels()
    if args.gemini:
        model_labels()
