from textwrap import dedent

import pytest

from engine.application.evidence.evidence_signals import chunk_evidence_tags
from engine.chunking.core.enterprise import enterprise_chunks


def python_hits(source):
    chunks = enterprise_chunks("auth.py", dedent(source).lstrip("\n"), "python")
    return [chunk for chunk in chunks if "jwt" in chunk_evidence_tags(chunk)]


@pytest.mark.parametrize(("binding", "call"), [
    ("import jwt as tokens", "tokens.encode(data, key)"),
    ("from jwt import decode as verify", "verify(data, key)"),
    ("from jose import jwt as tokens", "tokens.decode(data, key)"),
    ("from authlib.jose import jwt", "jwt.encode(data, key)"),
    ("import jose.jwt", "jose.jwt.decode(data, key)"),
])
def test_jwt_import_is_resolved_to_the_exact_call_chunk(binding, call):
    source = f"{binding}\n\ndef first(data,key):\n    return {call}\n\ndef unrelated():\n    return 'jwt.encode'\n"
    assert [(c["method_name"], c["start_line"], c["end_line"]) for c in python_hits(source)] == [("first", 3, 4)]


@pytest.mark.parametrize("body", [
    'def shadow(jwt: str):\n    return jwt.encode("utf8")',
    'def shadow():\n    jwt = "value"\n    return jwt.encode("utf8")',
    'def shadow():\n    from . import jwt\n    return jwt.encode("utf8")',
    'def shadow():\n    return [jwt.encode("utf8") for jwt in ["x"]]',
    'def shadow():\n    return lambda jwt: jwt.encode("utf8")',
    'def shadow():\n    def nested(jwt):\n        return jwt.encode("utf8")\n    return nested',
    'def shadow(value):\n    match value:\n        case {"token": jwt}:\n            return jwt.encode("utf8")',
])
def test_shadow_in_one_scope_does_not_erase_evidence_from_a_sibling(body):
    source = f"import jwt\n\n{body}\n\ndef real(data, key):\n    return jwt.encode(data,key)\n"
    assert [c["method_name"] for c in python_hits(source)] == ["real"]


def test_function_local_import_and_a_method_bypassing_class_attribute():
    hits = python_hits("""
        import jwt
        class Tokens:
            jwt = "label"
            display = jwt.encode("utf8")
            def verify(self, data, key):
                return jwt.decode(data, key)
        def signer(data,key):
            from jwt import encode as sign
            return sign(data,key)
    """)
    assert [c["method_name"] for c in hits] == ["verify", "signer"]


def test_only_token_windows_with_the_actual_call_get_the_signal_on_a_long_unicode_line():
    source = "import jwt as token_lib\ndef issue(key):\n    return [" + "'é'," * 600 + "token_lib.encode({}, key)]"
    hits = python_hits(source)
    assert hits and all("token_lib.encode" in c["chunk_content"] for c in hits)


def test_ambiguous_external_writes_do_not_prove_jwt():
    assert not python_hits("""
        import jwt
        def overwrite():
            global jwt
            jwt = "text"
        def use():
            return jwt.encode("utf8")
    """)


@pytest.mark.parametrize("name", ["CommandLineRunner", "ApplicationRunner"])
def test_spring_boot_runner_only_labels_the_cited_construct(name):
    source = f"""import org.springframework.boot.{name};
class Initializer implements {name} {{
    public void run(String... args) {{ System.out.println("started"); }}
}}
"""
    chunks = enterprise_chunks("Initializer.java", source, "java")
    tagged = [c for c in chunks if "springboot" in chunk_evidence_tags(c)]
    assert tagged and all("implements " + name in c["chunk_content"] for c in tagged)


@pytest.mark.parametrize(("imports", "declaration", "expected"), [
    ("", "class Setup implements org.springframework.boot.ApplicationRunner {}", True),
    ("import org.springframework.boot.CommandLineRunner;", "class Setup implements Runnable, CommandLineRunner {}", True),
    ("import org.springframework.boot.ApplicationRunner;", "class Setup { ApplicationRunner bean() { return args -> {}; } }", True),
    ("import org.springframework.boot.SpringApplication;", "class Setup implements CommandLineRunner {}", False),
    ("import com.example.CommandLineRunner;", "class Setup implements CommandLineRunner {}", False),
    ("import org.springframework.boot.CommandLineRunner;", "class Setup implements com.example.CommandLineRunner {}", False),
    ("import org.springframework.boot.CommandLineRunner;", 'class Setup { String label = "implements CommandLineRunner"; }', False),
])
def test_runner_type_requires_a_used_qualified_or_explicitly_imported_type(imports, declaration, expected):
    chunks = enterprise_chunks("Setup.java", imports + "\n" + declaration, "java")
    assert any("springboot" in chunk_evidence_tags(c) for c in chunks) is expected
