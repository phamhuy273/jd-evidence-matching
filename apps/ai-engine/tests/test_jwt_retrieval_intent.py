"""An explicit JWT action restricts JS/TS evidence before cosine ranking."""

import os
from uuid import uuid4

import pytest

from engine.application.evidence.evidence_scope import required_tags
from engine.application.evidence.evidence_signals import chunk_evidence_tags
from engine.chunking.core.enterprise import enterprise_chunks
from engine.infrastructure import postgres


@pytest.mark.parametrize(("context", "expected"), [
    ("Phát hành token JWT cho người dùng khi đăng nhập.", ("jwt_sign",)),
    ("Ký JWT cho khách hàng.", ("jwt_sign",)),
    ("Implement JWT issuance for the login flow.", ("jwt_sign",)),
    ("Generate access tokens using JWT.", ("jwt_sign",)),
    ("Xác minh JWT cho các request đến.", ("jwt_verify",)),
    ("Validate the signature of the JWT.", ("jwt_verify",)),
    ("Implement JWT signature verification.", ("jwt_verify",)),
    ("Phát hành và xác minh token JWT cho phiên đăng nhập.", ("jwt_sign", "jwt_verify")),
    ("Support JWT signing and verification.", ("jwt_sign", "jwt_verify")),
    ("Verify email addresses and issue JWTs.", ("jwt_sign",)),
    ("Sign invoices and use JWT for authentication.", ("jwt",)),
    ("Ký hợp đồng; cấu hình JWT và xác minh email.", ("jwt_config",)),
    ("JWT sign in is required.", ("jwt",)),
    ("JWT để đăng nhập, không cần ký JWT.", ("jwt",)),
    ("Decode tokens and configure JWT.", ("jwt_decode", "jwt_config")),
    ("Decode the JWT.", ("jwt_decode",)),
    ("Giải mã token JWT trong luồng đăng nhập.", ("jwt_decode",)),
    ("Cấu hình JWT cho các dịch vụ.", ("jwt_config",)),
    ("Support JWT configuration.", ("jwt_config",)),
    ("Configure the logger and decode QR codes. Experience with JWT.", ("jwt",)),
    ("Experience with JWT without decoding tokens.", ("jwt",)),
    ("Experience with JWT.", ("jwt",)),
    ("Viết kiểm thử cho luồng phát hành token JWT.", ("jwt_test_sign",)),
    ("Write integration tests for JWT signature verification.", ("jwt_test_verify",)),
    ("Sign JWTs in unit tests.", ("jwt_test_sign",)),
    ("Test email validation and issue JWTs.", ("jwt_sign",)),
])
def test_explicit_jwt_actions_are_bound_to_the_token(context, expected):
    assert required_tags("JSON Web Token", "SECURITY", context) == expected


@pytest.mark.skipif(os.getenv("RUN_VECTOR_DB_TESTS") != "1", reason="requires PostgreSQL with pgvector")
def test_pgvector_uses_action_before_top_k_and_preserves_other_jwt_languages():
    repo, only_tests = uuid4(), uuid4()
    with postgres.connect() as conn, conn.cursor() as cur:
        cur.execute("""CREATE TEMP TABLE code_chunks (
                       id int GENERATED ALWAYS AS IDENTITY, repo_id uuid, file_path text, start_line int DEFAULT 1,
                       end_line int DEFAULT 1, chunk_type text DEFAULT 'AST', chunk_content text,
                       embedding vector(3), evidence_tags text[]) ON COMMIT DROP""")
        cur.execute("SET LOCAL search_path = pg_temp, public")
        def service(method):
            return ("import { JwtService } from '@nestjs/jwt';\n"
                    "export class Auth { constructor(private tokens: JwtService) {}\n"
                    f"work(value: any) {{ return this.tokens.{method}(value); }} }}")

        sources = [
            ("config.ts", "typescript", "[1,0,0]", "import { JwtModule } from '@nestjs/jwt';\n"
             "export function configure(options) { return JwtModule.register(options); }"),
            ("read.js", "javascript", "[1,0,0]", "import jwt from 'jsonwebtoken';\n"
             "export function read(value) { return jwt.decode(value); }"),
            ("check.tsx", "tsx", "[0.85,0.4,0]", service("verifyAsync")),
            ("issue.ts", "typescript", "[0.6,0.8,0]", service("signAsync")),
        ]
        rows = [(repo, path, part["chunk_content"], vector, chunk_evidence_tags(part))
                for path, language, vector, source in sources for part in enterprise_chunks(path, source, language)]
        test_path = "backend/test/collab-invites.e2e-spec.ts"
        test_code = ("import { JwtService } from '@nestjs/jwt';\n"
                     "export function makeFixture() { const service = new JwtService(); return service.sign({}); }")
        for part in enterprise_chunks(test_path, test_code, "typescript"):
            rows.extend((repo_id, test_path, part["chunk_content"], "[1,0,0]", chunk_evidence_tags(part))
                        for repo_id in (repo, only_tests))
        rows.extend([(repo, path, path, vector, ["jwt", tag]) for path, tag, vector in (
            ("legacy.jsx", "source", "[1,0,0]"), ("Legacy.java", "java", "[0,0,1]"),
            ("legacy.py", "python", "[0,1,0]"))])
        cur.executemany("""INSERT INTO code_chunks (repo_id,file_path,chunk_content,embedding,evidence_tags)
                           VALUES (%s,%s,%s,%s::vector,%s)""",
                        rows)

        def paths(context, limit=10, *, repo_id=repo):
            hits = postgres.nearest_source_chunks(cur, [repo_id], [1, 0, 0], -1, limit,
                                                 tags=required_tags("JWT", "SECURITY", context))
            return [row[1] for row in hits]

        assert paths("Phát hành token JWT", limit=1) == ["issue.ts"]
        assert set(paths("Verify JWT")) == {"check.tsx", "Legacy.java", "legacy.py"}
        assert set(paths("Sign or verify tokens")) == {"check.tsx", "issue.ts", "Legacy.java", "legacy.py"}
        assert set(paths("Giải mã token")) == {"read.js", "Legacy.java", "legacy.py"}
        assert set(paths("JWT configuration")) == {"config.ts", "Legacy.java", "legacy.py"}
        assert set(paths("Dùng JWT")) == {row[1] for row in rows}
        assert paths("Phát hành token JWT khi đăng nhập.", repo_id=only_tests) == []
        assert paths("Write tests for issuing JWTs.", repo_id=only_tests) == [test_path]
        assert paths("Dùng JWT.", repo_id=only_tests) == [test_path]
