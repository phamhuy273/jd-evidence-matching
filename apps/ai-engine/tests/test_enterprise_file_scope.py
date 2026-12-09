import io
import logging
import os
from uuid import uuid4
from unittest.mock import patch

import pytest

from engine.application.evidence.evidence_scope import eligible_extensions, required_tags
from engine.application.evidence.evidence_signals import chunk_evidence_tags
from engine.application.evidence.source_kind import source_kind
from engine.chunking.core.enterprise import enterprise_chunks
from engine.infrastructure import postgres
from engine.infrastructure.github import fetch_repo_files
from .test_full_snapshot import snapshot_bytes


def test_snapshot_filters_generated_and_external_code_by_directory_with_reason_counts(caplog):
    keep = ["docs/Distillery.ts", "src/main/java/com/demo/vendor/Vendor.java", "api/src/App.kt",
            "api/src/test/resources/application-int.properties", "application.properties"]
    drop = ["Dist/copy.ts", "app/NODE_MODULES/dep.js", "Vendor/lib.kt", "web/third_party/react.js",
            "THIRD-PARTY/data.py", "static/a.MIN.JS", "private.properties", "gradle/script.kts"]
    with patch("engine.infrastructure.github.urllib.request.urlopen", return_value=io.BytesIO(snapshot_bytes(keep + drop))):
        with caplog.at_level(logging.INFO, logger="ai-engine.github_fetcher"):
            sources = list(fetch_repo_files("org", "repo", "a" * 40, include_project_files=True))
    assert [s["file_path"] for s in sources] == keep
    assert [s["language"] for s in sources][-3:] == ["kotlin", "spring_properties", "spring_properties"]
    for message in ["'generated_directory': 2", "'vendored_directory': 3", "'minified': 1", "'unsupported_type': 2"]:
        assert message in caplog.text


@pytest.mark.parametrize(("code", "boot"), [
    ("import org.springframework.boot.autoconfigure.SpringBootApplication as Boot\n@Boot class Demo", True),
    ("import org.springframework.boot.runApplication\nfun main(args: Array<String>) = runApplication<Demo>(*args)", True),
    ("class Runner : org.springframework.boot.CommandLineRunner", True),
    ("@org.springframework.boot.test.context.SpringBootTest\nclass DemoTest", True),
    ("import demo.SpringBootApplication\n@SpringBootApplication class Demo", False),
    ('import org.springframework.boot.runApplication\nfun sample() = "runApplication<Demo>()"', False),
    ("import org.springframework.boot.runApplication\n/* runApplication<Demo>() */\nclass Demo", False),
])
def test_kotlin_requires_framework_usage_with_import_provenance(code, boot):
    [chunk] = enterprise_chunks("src/main/kotlin/Demo.kt", code, "kotlin")
    tags = chunk_evidence_tags(chunk)
    assert "kotlin" in tags and "java" not in tags and ("springboot" in tags) == boot
    assert chunk["chunk_content"] == code
    assert ".kt" in eligible_extensions("Spring Boot") and ".kt" not in eligible_extensions("Java")


def test_kotlin_windows_keep_boot_out_of_unrelated_code_and_comment_only_sources():
    imports = "import org.springframework.boot.runApplication\n"
    filler = "\n".join(f"val v{i} = {i}" for i in range(200))
    code = imports + filler + "\nfun main() = runApplication<Demo>()\n"
    chunks = enterprise_chunks("Demo.kt", code, "kotlin")
    assert len(chunks) > 1
    for chunk in chunks:
        assert ("springboot" in chunk_evidence_tags(chunk)) == ("runApplication<Demo>()" in chunk["chunk_content"])
    assert enterprise_chunks("Example.kt", imports + '/* @SpringBootApplication */', "kotlin") == []


@pytest.mark.parametrize(("path", "kind", "expected"), [
    ("src/main/java/a/Model.java", "AST_CLASS", "application"),
    ("src/test/kotlin/a/Main.kt", "KOTLIN_SOURCE", "test"),
    ("web/a.spec.ts", "AST_FUNCTION", "test"),
    ("src/main/java/org/demo/Contest.java", "AST_CLASS", "application"),
    ("src/integrationTest/resources/application-ci.properties", "CONFIG_SPRING_PROPERTIES", "test_configuration"),
    ("application-test.properties", "CONFIG_SPRING_PROPERTIES", "test_configuration"),
    ("deploy/compose.yml", "CONFIG_COMPOSE", "configuration"),
])
def test_evidence_classification_uses_path_and_chunk_type(path, kind, expected):
    assert source_kind(path, kind) == expected


def _settings():
    return ("! spring.main.banner-mode=off\n"
            "spring.datasource.username=private_user\n"
            "spring.datasource.password=private_secret\n"
            "spring.datasource.url=jdbc:postgresql://private_user:private_secret@host/db?ssl=true\n"
            "spring.application.name=private_name\n"
            "spring.jpa.open-in-view=false\n"
            "spring.main.banner-mode=secret_string\n"
            "misc.text=unrelated\\\n"
            "spring.main.banner-mode=off\n"
            "spring.profiles.active=\n")


def test_properties_ranges_only_include_the_recognized_key_safe_enum_or_jdbc_scheme():
    chunks = enterprise_chunks("application.properties", _settings(), "spring_properties")
    assert [(c["start_line"], c["chunk_content"]) for c in chunks] == [
        (4, "spring.datasource.url=jdbc:postgresql:"), (5, "spring.application.name"), (6, "spring.jpa.open-in-view=false")]
    assert all(c["end_line"] == c["start_line"] and c["chunk_content"] in _settings().splitlines()[c["start_line"] - 1] for c in chunks)
    assert "private" not in str(chunks) and "secret" not in str(chunks)
    assert "postgresql" in chunk_evidence_tags(chunks[0])
    assert all("springboot" in chunk_evidence_tags(c) for c in chunks)
    assert ".properties" in eligible_extensions("Spring Boot") and ".properties" not in eligible_extensions("Java")
    explicit = required_tags("Spring Boot", context="Khởi động ứng dụng Spring Boot.")
    assert all(set(explicit).isdisjoint(chunk_evidence_tags(c)) for c in chunks)
    for path, language, code in [
        ("App.java", "java", "import org.springframework.boot.SpringApplication;\nclass App { void run() { SpringApplication.run(App.class); } }"),
        ("App.kt", "kotlin", "import org.springframework.boot.runApplication\nfun main() = runApplication<App>()"),
    ]:
        assert any(set(explicit).intersection(chunk_evidence_tags(c)) for c in enterprise_chunks(path, code, language))


def test_dynamic_datasource_and_profiles_keep_only_the_key_without_inferring_database_engine():
    source = ("spring.datasource.url=${DB_URL:jdbc:postgresql://private_user:private_password@private_host/store}\n"
              "spring.profiles.active=${private_profile:example}\n")
    chunks = enterprise_chunks("application-prod.properties", source, "spring_properties")
    assert [c["chunk_content"] for c in chunks] == ["spring.datasource.url", "spring.profiles.active"]
    assert "private" not in str(chunks) and not any("postgresql" in chunk_evidence_tags(c) for c in chunks)


def test_spring_yaml_filter_redacts_secrets_and_extracts_safe_config_and_drivers():
    keep = ["src/main/resources/application.yml", "src/test/resources/application-test.yaml"]
    drop = [".github/workflows/ci.yml", "config/private.yaml"]
    with patch("engine.infrastructure.github.urllib.request.urlopen", return_value=io.BytesIO(snapshot_bytes(keep + drop))):
        sources = list(fetch_repo_files("org", "repo", "a" * 40, include_project_files=True))
    assert [(s["file_path"], s["language"]) for s in sources] == [
        ("src/main/resources/application.yml", "spring_yaml"),
        ("src/test/resources/application-test.yaml", "spring_yaml"),
    ]
    assert source_kind("application-test.yml", "CONFIG_SPRING_YAML") == "test_configuration"
    assert source_kind("src/main/resources/application.yml", "CONFIG_SPRING_YAML") == "configuration"

    yml = (
        "# spring.main.banner-mode: off\n"
        "spring:\n"
        "  application:\n"
        "    name: private-service\n"
        "  datasource:\n"
        "    username: private_user\n"
        "    password: private_secret\n"
        "    url: \"jdbc:postgresql://private_user:private_secret@host/db\" # inline comment\n"
        "  jpa:\n"
        "    open-in-view: false\n"
        "    hibernate:\n"
        "      ddl-auto: update\n"
        "  data:\n"
        "    redis:\n"
        "      url: rediss://:private_secret@redis:6379/0\n"
        "  notes: |\n"
        "    spring:\n"
        "      main:\n"
        "        banner-mode: off\n"
        "---\n"
        "spring:\n"
        "  datasource.url: ${DB_URL:jdbc:mysql://private_user:private_secret@host/db}\n"
        "  datasource:\n"
        "    driver-class-name: org.postgresql.Driver\n"
        "  jpa:\n"
        "    database: postgresql\n"
        "    database-platform: org.hibernate.dialect.PostgreSQLDialect\n"
        "  profiles.active: ${private_profile:prod}\n"
        "---\n"
        "- name: list-item-not-root\n"
        "  spring:\n"
        "    datasource:\n"
        "      url: jdbc:postgresql://private:secret@list-host/db\n"
    )
    chunks = enterprise_chunks("src/main/resources/application.yml", yml, "spring_yaml")
    lines = yml.splitlines()
    assert [(c["start_line"], c["chunk_content"]) for c in chunks] == [
        (4, "name"),
        (8, 'url: "jdbc:postgresql:'),
        (10, "open-in-view: false"),
        (12, "ddl-auto: update"),
        (15, "url: rediss://"),
        (22, "datasource.url"),
        (24, "driver-class-name: org.postgresql.Driver"),
        (26, "database: postgresql"),
        (27, "database-platform: org.hibernate.dialect.PostgreSQLDialect"),
        (28, "profiles.active"),
    ]
    assert all(c["end_line"] == c["start_line"] and c["chunk_content"] in lines[c["start_line"] - 1] for c in chunks)
    assert "private" not in str(chunks) and "secret" not in str(chunks)
    assert "postgresql" in chunk_evidence_tags(chunks[1])
    assert "redis" in chunk_evidence_tags(chunks[4])
    assert "mysql" not in chunk_evidence_tags(chunks[5])
    assert "postgresql" in chunk_evidence_tags(chunks[6])
    assert "postgresql" in chunk_evidence_tags(chunks[7])
    assert "postgresql" in chunk_evidence_tags(chunks[8])
    assert all("springboot" in chunk_evidence_tags(c) for c in chunks)
    assert source_kind("src/main/resources/application.yml", "CONFIG_SPRING_YAML") == "configuration"
    assert source_kind("application-test.yml", "CONFIG_SPRING_YAML") == "test_configuration"
    assert source_kind("src/test/resources/application.yaml", "CONFIG_SPRING_YAML") == "test_configuration"
    assert ".yml" in eligible_extensions("Spring Boot") and ".yaml" in eligible_extensions("Spring Boot")
    assert ".yml" not in eligible_extensions("Java")
    explicit = required_tags("Spring Boot", context="Khởi động ứng dụng Spring Boot.")
    assert all(set(explicit).isdisjoint(chunk_evidence_tags(c)) for c in chunks)


@pytest.mark.skipif(os.getenv("RUN_VECTOR_DB_TESTS") != "1", reason="requires PostgreSQL with pgvector")
def test_properties_pgvector_stores_and_cites_only_safe_snippets():
    repo = uuid4()
    path = "src/test/resources/application.properties"
    chunks = enterprise_chunks(path, _settings(), "spring_properties")
    with postgres.connect() as conn, conn.cursor() as cur:
        cur.execute("""CREATE TEMP TABLE code_chunks (
            id integer GENERATED ALWAYS AS IDENTITY, repo_id uuid, file_path text, class_name text, method_name text,
            start_line integer, end_line integer, context_header text, chunk_content text, chunk_type text,
            embedding vector(3), evidence_tags text[], embedding_cache_key text) ON COMMIT DROP""")
        postgres.insert_chunks(cur, repo, chunks, [[0.1, 0.2, 0.3]] * len(chunks))
        hits = postgres.nearest_source_chunks(cur, [repo], [0.1, 0.2, 0.3], 0.35, tags=required_tags("PostgreSQL"))
        [hit] = hits
        assert (hit[1], hit[2], hit[3], hit[5]) == (path, 4, 4, "spring.datasource.url=jdbc:postgresql:")
        assert source_kind(hit[1], hit[4]) == "test_configuration"
        cur.execute("SELECT context_header,chunk_content FROM code_chunks")
        stored = str(cur.fetchall())
        assert "private" not in stored and "secret" not in stored
