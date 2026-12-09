import pytest

from engine.application.evidence.evidence_signals import chunk_evidence_tags
from engine.chunking.core.enterprise import enterprise_chunks


def tagged(source, path="src/main/java/shop/App.java", language="java"):
    return [(c["chunk_content"], set(chunk_evidence_tags(c))) for c in enterprise_chunks(path, source, language)]


SERVICE = """import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
@Service class Orders {
    @Transactional public Order reserve(Order order) {
        inventory.reserve(order);
        return repository.save(order);
    }
    String name() { return "process(" + "save()"; }
    Order echo(Order value) { return value; }
    Order load(String id) { return repository.findById(id); }
}"""


def test_marks_cited_workflow_without_turning_a_spring_service_into_boot_evidence():
    rows = tagged(SERVICE)
    code, tags = next(row for row in rows if "return repository.save" in row[0])
    assert {"java", "impl_java_workflow", "impl_spring_method"} <= tags
    assert "springboot" not in tags and "boot_application_anchor" not in tags
    assert all("impl_java_workflow" not in others for snippet, others in rows if snippet != code)


@pytest.mark.parametrize("path", ["src/test/java/shop/Orders.java", "fixtures/Orders.java", "src/config/Orders.java"])
def test_support_code_does_not_enter_the_java_implementation_pool(path):
    assert all("impl_java_workflow" not in tags for _, tags in tagged(SERVICE, path))


def test_spring_method_needs_the_actual_annotation_binding_on_the_method_or_its_class():
    src = SERVICE.replace("org.springframework.stereotype.Service", "acme.Service").replace(
        "org.springframework.transaction.annotation.Transactional", "acme.Transactional")
    _, tags = next(row for row in tagged(src) if "return repository.save" in row[0])
    assert "impl_java_workflow" in tags and "impl_spring_method" not in tags


def test_route_body_must_contain_behavior_and_a_verified_route_in_that_class():
    src = """import org.springframework.web.bind.annotation.*;
@RestController class Orders {
    @PostMapping Order create(Order request) { return service.create(request); }
    @GetMapping String demo() { return "test"; }
    String helper() { return service.read(); }
}"""
    rows = tagged(src)
    assert [code for code, tags in rows if "impl_http_handler" in tags] == [
        '@PostMapping Order create(Order request) { return service.create(request); }']
    assert all("impl_java_workflow" not in tags for _, tags in rows)
    assert "impl_spring_method" in next(tags for c, tags in rows if "service.create" in c)


def test_real_boot_anchor_excludes_tests_shadowing_and_plain_boot_named_classes():
    src = """import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.SpringApplication;
@SpringBootApplication class Main {
    public static void main(String[] args) { SpringApplication.run(Main.class, args); }
}"""
    rows = tagged(src)
    assert sum("boot_application_anchor" in tags for _, tags in rows) == 2
    assert all("boot_application_anchor" not in tags for _, tags in tagged(src, "src/test/java/Main.java"))
    for shadowed in (
        src.replace("@SpringBootApplication class Main", "class Main").replace(
            "String[] args", "Fake SpringApplication, String[] args"),
        src.replace("org.springframework.boot.", "acme."),
    ):
        assert all("boot_application_anchor" not in tags for _, tags in tagged(shadowed))


def test_jpa_mapping_role_needs_real_field_and_class_annotation():
    src = """import jakarta.persistence.*;
@Entity class Order {
  @OneToMany List<Item> items;
}
class Other {
  @Id String fake;
}"""
    rows = tagged(src)
    assert sum("role_jpa_mapping" in tags for _, tags in rows) == 1
    assert "@OneToMany" in next(code for code, tags in rows if "role_jpa_mapping" in tags)


def test_python_route_quality_requires_receiver_binding_and_real_executable_handler():
    src = """from fastapi import APIRouter
router = APIRouter()
@router.get("/orders")
def orders():
    return store.list_orders()

@router.get("/stub")
def stub():
    pass

router = Example()
@router.post("/other")
def fake():
    return store.create()
"""
    rows = tagged(src, "api/orders.py", "python")
    selected = [text for text, tags in rows if "impl_http_handler" in tags]
    assert len(selected) == 1 and "store.list_orders" in selected[0]

@pytest.mark.parametrize("package", ["", "package actual.module;\n"])
def test_package_for_spring_module_comes_from_java_declaration(package):
    comment = "/*\npackage wrong.module;\n*/\n"
    body = "class Worker { public int run() { return 1; } }"
    chunks = enterprise_chunks("src/main/java/Worker.java", comment + package + body, "java")
    assert chunks
    for chunk in chunks:
        assert "wrong.module" not in chunk["context_header"]
        assert chunk["context_header"].endswith("// Package: actual.module") == bool(package)


def test_spring_advice_scheduled_event_and_repository_components():
    src = """import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.context.event.EventListener;
import org.springframework.stereotype.Component;
import org.springframework.stereotype.Repository;
@RestControllerAdvice class Errors {
    @ExceptionHandler(RuntimeException.class)
    public ErrorDto handle(RuntimeException ex) { return mapper.toDto(ex); }
    @ExceptionHandler(IllegalArgumentException.class)
    public ErrorDto handleMultiStep(IllegalArgumentException ex, HttpRequest req) {
        if (validator.isCustom(ex)) {
            throw ex;
        }
        return mapper.toDto(req.getPath(), ex.getMessage());
    }
    @ExceptionHandler(IllegalStateException.class)
    public String noop(IllegalStateException ex) { return "bad"; }
}
@Component class Jobs {
    @Scheduled(fixedDelay = 1000)
    public void sync() { syncService.runAll(); }
    @EventListener
    public void onOrder(OrderEvent event) { auditService.record(event); }
}
@Repository class CustomOrderRepo {
    public void bulkClose(List<Long> ids) {
        if (!ids.isEmpty()) {
            entityManager.createQuery("update Order set closed = true").setParameter("ids", ids).executeUpdate();
        }
    }
}"""
    rows = tagged(src)
    handle_tags = next(tags for c, tags in rows if "mapper.toDto(ex)" in c)
    assert {"springmvc", "spring", "impl_spring_method"} <= handle_tags
    assert "rest_server" not in handle_tags and "impl_http_handler" not in handle_tags
    assert "impl_java_workflow" not in handle_tags

    multi_err_tags = next(tags for c, tags in rows if "validator.isCustom" in c)
    assert {"springmvc", "spring", "impl_spring_method"} <= multi_err_tags
    assert "impl_java_workflow" not in multi_err_tags

    noop_tags = next(tags for c, tags in rows if 'return "bad"' in c)
    assert "impl_spring_method" not in noop_tags

    sync_tags = next(tags for c, tags in rows if "syncService.runAll" in c)
    event_tags = next(tags for c, tags in rows if "auditService.record" in c)
    assert {"spring", "impl_spring_method"} <= sync_tags
    assert {"spring", "impl_spring_method"} <= event_tags

    repo_tags = next(tags for c, tags in rows if "executeUpdate()" in c)
    assert {"java", "impl_java_workflow", "impl_spring_method"} <= repo_tags


def test_java_chaining_captures_mutations_but_skips_builders_and_single_line_delegations():
    src = """import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.bind.annotation.*;
import org.springframework.http.ResponseEntity;
@Service class ChainedService {
    @Transactional public void purge(Long id) {
        entityManager.createQuery("delete from Order where id = :id").setParameter("id", id).executeUpdate();
    }
    public Order findOne(Long id) {
        return repository.findById(id).orElseThrow();
    }
    public Order buildOnly() {
        return Order.builder().id(1L).name("demo").build();
    }
}
@RestController class PingController {
    @GetMapping("/ping")
    public ResponseEntity<String> ping() {
        return ResponseEntity.ok().header("X-Test", "1").body("pong");
    }
    @GetMapping("/dto")
    public Order dto() {
        return Order.builder().id(1L).name("demo").build();
    }
}"""
    rows = tagged(src)
    purge_tags = next(tags for c, tags in rows if "executeUpdate()" in c)
    assert {"impl_java_workflow", "impl_spring_method"} <= purge_tags

    for marker in ("orElseThrow()", "buildOnly()", 'body("pong")', "Order dto()"):
        tags = next(tags for c, tags in rows if marker in c)
        assert "impl_java_workflow" not in tags
        assert "impl_http_handler" not in tags


