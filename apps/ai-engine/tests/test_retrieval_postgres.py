"""Deterministic pgvector regression. Set RUN_VECTOR_DB_TESTS=1 against a PostgreSQL with pgvector."""

import os
from uuid import uuid4

import pytest

from engine.infrastructure import postgres


@pytest.mark.skipif(os.getenv("RUN_VECTOR_DB_TESTS") != "1", reason="requires PostgreSQL with pgvector")
def test_eligibility_dedup_threshold_and_repo_boundaries_before_limit():
    repo, other = uuid4(), uuid4()
    with postgres.connect() as conn, conn.cursor() as cur:
        cur.execute("""CREATE TEMP TABLE code_chunks (
                       id integer GENERATED ALWAYS AS IDENTITY, repo_id uuid, file_path text, chunk_type text,
                       start_line integer DEFAULT 1, end_line integer DEFAULT 1, chunk_content text,
                       embedding vector(3), evidence_tags text[]) ON COMMIT DROP""")
        cur.execute("SET LOCAL search_path = pg_temp, public")
        rows = [(repo, f"Misleading{i}.tsx", "AST_FUNCTION", f"label {i}", "[1,0,0]", ["typescript", "source"])
                for i in range(8)]
        rows.extend([
            (other, "External.java", "AST_METHOD", "other repo", "[1,0,0]", ["junit", "source"]),
            (repo, "README.md", "PROJECT_CONTEXT", "context only", "[1,0,0]", ["junit", "source"]),
            (repo, "Empty.java", "AST_METHOD", "zero vector", "[0,0,0]", ["junit", "source"]),
            (repo, "NoMatch.java", "AST_METHOD", "below threshold", "[0,1,0]", ["junit", "source"]),
            (repo, "WrongLanguage.ts", "AST_METHOD", "incompatible source", "[1,0,0]", ["junit", "source"]),
            (repo, "WrongTechnology.java", "AST_METHOD", "unrelated method", "[1,0,0]", ["source"]),
            (repo, "Weak.java", "AST_METHOD", "opposite vector", "[-1,0,0]", ["junit", "source"]),
            (repo, "Valid.JAVA", "AST_METHOD", "real case", "[0.8,0.6,0]", ["junit", "source"]),
            (repo, "Another.java", "AST_METHOD", "second case", "[0.6,0.8,0]", ["junit", "source"]),
        ])
        rows.extend((repo, f"Copy{i}.java", "AST_METHOD", "real case", "[0.7,0.7,0]", ["junit", "source"])
                    for i in range(8))
        cur.executemany("""INSERT INTO code_chunks (repo_id,file_path,chunk_type,chunk_content,embedding,evidence_tags)
                           VALUES (%s,%s,%s,%s,%s::vector,%s)""", rows)
        hits = postgres.nearest_source_chunks(cur, [repo], [1, 0, 0], 0.35, 5, tags=("junit",), extensions=(".java",))
        assert [(r[1], r[5]) for r in hits] == [("Valid.JAVA", "real case"), ("Another.java", "second case")]
        assert [r[-1] for r in hits] == sorted([r[-1] for r in hits], reverse=True)
        eligible = postgres.nearest_source_chunks(cur, [repo], [1, 0, 0], -1.0, tags=("junit",), extensions=(".java",))
        assert [(r[1], round(r[-1], 2)) for r in eligible] == [
            ("Valid.JAVA", 0.8), ("Another.java", 0.6), ("NoMatch.java", 0.0), ("Weak.java", -1.0)]
        assert postgres.nearest_source_chunks(cur, [repo], [1, 0, 0], -1.0, tags=("go",)) == []
        assert postgres.nearest_source_chunks(cur, [repo], [1, 0, 0], 0.35, tags=()) == []
        assert len(postgres.nearest_source_chunks(cur, [repo], [1, 0, 0], 0.35, 5)) == 5
