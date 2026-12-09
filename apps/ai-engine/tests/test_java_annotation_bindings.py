import pytest

from engine.application.evidence.evidence_signals import chunk_evidence_tags
from engine.chunking.core.enterprise import enterprise_chunks


def tagged(source, tag):
    return [chunk["chunk_content"] for chunk in enterprise_chunks("src/App.java", source, "java")
            if tag in chunk_evidence_tags(chunk)]


@pytest.mark.parametrize(("imports", "annotation", "expected"), [
    ("import org.junit.jupiter.api.Test;", "@Test", True),
    ("import org.junit.jupiter.api.*;", "@Test", True),
    ("", "@org.junit.jupiter.api.Test", True),
    ("import org.junit.jupiter.api.Assertions;\nimport team.audit.Test;", "@Test", False),
    ("import org.junit.jupiter.api.*;\nimport team.audit.Test;", "@Test", False),
    ("import org.junit.jupiter.api.*;\nimport org.junit.*;", "@Test", False),
    ("import org.junit.jupiter.api.Test;", "@team.audit.Test", False),
])
def test_resolves_annotation_itself(imports, annotation, expected):
    source = imports + "\nclass Demo {\n" + annotation + " void example() {}\n}"
    assert bool(tagged(source, "junit")) is expected


def test_local_annotation_shadows_wildcard_only_inside_its_scope():
    source = """import org.junit.jupiter.api.*;
class Fake {
  @interface Test {}
  @Test void fake() {}
}
class Real {
  @Test void real() {}
}"""
    hits = tagged(source, "junit")
    assert len(hits) == 1 and "real()" in hits[0]


@pytest.mark.parametrize(("imports", "annotation", "wrong_tag"), [
    ("import org.springframework.context.ApplicationContext;", "Service", "spring"),
    ("import org.springframework.web.bind.annotation.GetMapping;", "RestController", "rest_server"),
    ("import jakarta.persistence.EntityManager;", "Entity", "jpa"),
])
def test_unrelated_package_import_cannot_validate_local_annotation(imports, annotation, wrong_tag):
    assert not tagged(f"{imports}\n@interface {annotation} {{}}\n@{annotation} class Own {{}}", wrong_tag)


def test_wildcard_controller_applies_to_its_handlers_only():
    source = """import org.springframework.web.bind.annotation.*;
import org.springframework.stereotype.Controller;
import org.springframework.http.ResponseEntity;
@RestController class Api {
  @GetMapping public String data() { return "data"; }
  String helper() { return "x"; }
  class Inner {
    @GetMapping public String nestedView() { return "view"; }
  }
}
@Controller class Pages {
  @GetMapping public String html() { return "home"; }
  @ResponseBody @PostMapping String save() { return "ok"; }
  @GetMapping public ResponseEntity<String> json() { return ResponseEntity.ok("ok"); }
}"""
    hits = tagged(source, "rest_server")
    for method in ("data()", "save()", "json()"):
        assert any(method in hit for hit in hits)
    for method in ("helper()", "nestedView()", "html()"):
        assert not any(method in hit for hit in hits)


@pytest.mark.parametrize(("declaration", "expected"), [
    ("@GetMapping public String home() { return \"view\"; }", False),
    ("@GetMapping public String home(ResponseEntity<?> arg) { return \"view\"; }", False),
    ("@GetMapping public String home() { ResponseEntity.ok(1); return \"view\"; }", False),
    ("@GetMapping public List<ResponseEntity<?>> home() { return null; }", False),
    ("@GetMapping public <ResponseEntity> ResponseEntity home() { return null; }", False),
    ("@GetMapping public org.acme.ResponseEntity<?> home() { return null; }", False),
    ("@org.acme.GetMapping @ResponseBody public String home() { return \"view\"; }", False),
    ("@GetMapping @org.acme.ResponseBody public String home() { return \"view\"; }", False),
    ("@GetMapping @ResponseBody public String home() { return \"ok\"; }", True),
    ("@GetMapping public org.springframework.http.ResponseEntity<List<User>> home() { return null; }", True),
    ("@GetMapping public HttpEntity<String> home() { return null; }", True),
])
def test_detached_method_requires_visible_rest_semantics(declaration, expected):
    chunk = dict(file_path="src/App.java", chunk_type="AST_METHOD", chunk_content=declaration,
                 source_imports=["import org.springframework.web.bind.annotation.*;",
                                 "import org.springframework.web.bind.annotation.RestController;",
                                 "import org.springframework.http.*;"])
    assert ("rest_server" in chunk_evidence_tags(chunk)) is expected


@pytest.mark.parametrize("shadow", [
    "class ResponseEntity<T> {}",
    "@interface GetMapping {}",
])
def test_local_type_or_mapping_cannot_validate_response_entity_in_same_class(shadow):
    source = f"""import org.springframework.web.bind.annotation.*;
import org.springframework.http.ResponseEntity;
class Web {{
  {shadow}
  @GetMapping public ResponseEntity<String> home() {{ return null; }}
}}"""
    assert not tagged(source, "rest_server")


@pytest.mark.parametrize(("imports", "body", "expected_tag", "forbidden_tag"), [
    ("import org.springframework.boot.context.properties.ConfigurationProperties;",
     '@ConfigurationProperties(prefix = "app") class AppProps { String host; }',
     "springboot", "boot_application_anchor"),
    ("import org.springframework.security.config.annotation.method.configuration.EnableMethodSecurity;",
     "@EnableMethodSecurity class MethodSecurityConfig {}",
     "springsecurity", "rest_server"),
    ("import org.springframework.data.jpa.repository.Query;",
     'interface OrderRepo { @Query("select o from Order o") List<Order> active(); }',
     "role_jpa_query", "role_jpa_mapping"),
])
def test_new_spring_and_jpa_annotations_require_real_package_imports(imports, body, expected_tag, forbidden_tag):
    assert tagged(f"{imports}\n{body}", expected_tag)
    assert not tagged(f"{imports}\n{body}", forbidden_tag)
    fake_imports = imports.replace("org.springframework.", "acme.")
    assert not tagged(f"{fake_imports}\n{body}", expected_tag)
    if expected_tag == "role_jpa_query":
        assert tagged(f"{imports}\n{body}", "jpa")
        assert tagged(f"{imports}\n{body}", "springdata")
        assert not [c for c in enterprise_chunks("src/test/java/OrderRepo.java", f"{imports}\n{body}", "java")
                    if "role_jpa_query" in chunk_evidence_tags(c)]
