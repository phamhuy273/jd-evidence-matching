from engine.application.jd.skill_context import resolve_skill_context


def test_context_from_approved_excerpt_wins_over_legacy_inference():
    assert resolve_skill_context("Java", "Java 17", "Use Java 17 for the API.") == "Java 17"


def test_legacy_jd_uses_only_a_unique_verbatim_sentence():
    expected = "Build HTTP REST APIs in Java using Spring Boot."
    assert resolve_skill_context("REST API", None, "Background.\n" + expected) == expected
    assert resolve_skill_context("Java", "", "Frontend needs JavaScript.\n" + expected) == expected
    assert resolve_skill_context("Java", "", "Frontend needs JavaScript.") == ""
    assert resolve_skill_context("REST API", "", "Build REST APIs. Consume REST APIs.") == ""
