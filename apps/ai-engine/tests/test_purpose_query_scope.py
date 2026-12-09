"""Only a verified Boot entry in the same snapshot, module and package can support a service method."""

import os
from uuid import uuid4

import pytest

from engine.infrastructure import postgres


pytestmark = pytest.mark.skipif(os.getenv("RUN_VECTOR_DB_TESTS") != "1", reason="requires PostgreSQL with pgvector")


@pytest.fixture
def index():
    with postgres.connect() as conn, conn.cursor() as cursor:
        cursor.execute("""CREATE TEMP TABLE code_chunks (
            id integer GENERATED ALWAYS AS IDENTITY, repo_id uuid, file_path text, chunk_type text,
            start_line integer DEFAULT 1, end_line integer DEFAULT 3, context_header text, chunk_content text,
            embedding vector(3), evidence_tags text[]
        ) ON COMMIT DROP""")
        cursor.execute("SET LOCAL search_path = pg_temp, public")
        yield cursor
        conn.rollback()


def add(cur, repo, path, package, label, tags):
    cur.execute("""INSERT INTO code_chunks
            (repo_id,file_path,chunk_type,context_header,chunk_content,embedding,evidence_tags)
            VALUES (%s,%s,'AST_METHOD',%s,%s,'[1,0,0]'::vector,%s::text[])""",
                (repo, path, f"// File: {path}\n// Package: {package}", label, tags))


def search(cur, repos, intent="implementation"):
    return postgres.ranked_source_candidates(cur, repos, [1, 0, 0], skill="Spring Boot",
                                             intent=intent, tags=("springboot",), extensions=None)


@pytest.mark.parametrize("module", ["", "platform/backend/"])
def test_context_is_bound_to_same_repo_module_and_package_tree(index, module):
    own, foreign = uuid4(), uuid4()
    root = module + "src/main/java/com/demo/"
    anchor = root + "Application.java"
    add(index, own, anchor, "com.demo", "boot", ["boot_application_anchor", "springboot"])
    add(index, own, root + "DirectService.java", "com.demo", "same package", ["impl_spring_method"])
    add(index, own, root + "billing/Service.java", "com.demo.billing", "sub-package", ["impl_spring_method"])
    add(index, own, root + "Plain.java", "com.demo", "pure Java", ["impl_java_workflow"])
    add(index, own, module + "src/main/java/com/demo2/Service.java", "com.demo2", "near-name", ["impl_spring_method"])
    add(index, own, module + "sub/src/main/java/com/demo/Service.java", "com.demo", "nested module", ["impl_spring_method"])
    add(index, own, module + "src/test/java/com/demo/Test.java", "com.demo", "test class", ["impl_spring_method"])
    add(index, foreign, root + "Service.java", "com.demo", "other repo", ["impl_spring_method"])

    hits = search(index, [own, foreign])
    companions = {hit.code: hit.anchor for hit in hits if hit.anchor}
    assert companions == {"same package": [anchor, 1, 3], "sub-package": [anchor, 1, 3]}
    assert {hit.code for hit in hits} == set(companions) | {"boot"}
    assert {hit.code for hit in search(index, [own, foreign], "startup")} == {"boot"}


def test_boot_test_or_properties_alone_cannot_attach_plain_spring_service(index):
    repo = uuid4()
    add(index, repo, "src/main/java/org/sample/Service.java", "org.sample", "service", ["impl_spring_method"])
    add(index, repo, "src/main/resources/application.properties", "", "name", ["springboot"])
    add(index, repo, "src/test/java/org/sample/Test.java", "org.sample", "test launcher",
        ["springboot", "boot_application_anchor"])
    hits = search(index, [repo])
    assert {hit.code for hit in hits} == {"name", "test launcher"}
    assert all(hit.anchor is None for hit in hits)
