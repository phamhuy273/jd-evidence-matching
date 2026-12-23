import pytest
from fastapi.testclient import TestClient

from engine.application.evidence.evidence_scope import required_tags, retrievable_skill_name
from engine.application.jd.jd_requirements import alternative_id
from engine.application.jd.jd_skills import approved_choices_need_review
from engine.infrastructure import gemini
from main import app


client = TestClient(app)


def proposal(name, quote="", priority="MANDATORY"):
    return {"skill_name": name, "original_context": quote, "category": "TECH", "importance": priority}


def test_capability_list_round_trips_to_direct_retrieval_only():
    names = client.get("/api/v1/jobs/skill-capabilities").json()["data"]["skills"]
    assert len(names) == len(set(names))
    assert {"Java", "JPA/Hibernate", "JWT", "REST API", "PostgreSQL", "MySQL"}.issubset(names)
    assert set(names).isdisjoint({"OOP", "Git", "RabbitMQ", "Oracle", "Clean Code"})
    assert all(retrievable_skill_name(name) == name and required_tags(name) for name in names)


def test_extract_projects_real_jd_wording_into_scored_and_excluded(monkeypatch):
    quote = "Build RESTful APIs with Java 17, Hibernate/JPA, JWT, MySQL and Git."
    abstract = "OOP and Clean Code are mandatory."
    def fake_model(prompt, validate, schema):
        assert "PostgreSQL" in prompt and "JUnit" in prompt
        return validate([proposal(name, quote) for name in ("RESTful APIs", "Java 17", "Hibernate/JPA", "JWT", "MySQL", "Git")]
                        + [proposal("OOP", abstract), proposal("Clean Code", abstract)])
    monkeypatch.setattr(gemini, "generate_json", fake_model)
    response = client.post("/api/v1/jobs/extract-skills", json={"job_title": "Backend", "raw_jd_text": quote + " " + abstract})
    assert response.status_code == 200
    data = response.json()["data"]
    assert [skill["skill_name"] for skill in data["skills"]] == ["REST API", "Java", "JPA/Hibernate", "JWT", "MySQL"]
    assert data["skills"][1]["original_context"] == quote
    assert [skill["skill_name"] for skill in data["excluded_skills"]] == ["Git", "OOP", "Clean Code"]


@pytest.mark.parametrize("skills", [[], [proposal("OOP", "OOP"), proposal("Git", "Git")]])
def test_no_supported_technology_returns_empty_normal_result(monkeypatch, skills):
    monkeypatch.setattr(gemini, "generate_json", lambda prompt, validate, schema: validate(skills))
    response = client.post("/api/v1/jobs/extract-skills", json={"job_title": "Developer", "raw_jd_text": "Team members apply OOP and Git."})
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["skills"] == []
    assert len(data["excluded_skills"]) == len(skills)


def test_filter_manual_entries_and_prefer_mandatory_alias_with_its_own_quote():
    required = "Experience with JUnit5 and RESTful APIs is required."
    optional = "Prefer JUnit Jupiter."
    rows = [proposal("JUnit Jupiter", optional, "PREFERRED"), proposal("JUnit 5", required),
            proposal("REST API"), proposal("SQL"), proposal("Java"), proposal("FastAPI", "We use FastAPI")]
    response = client.post("/api/v1/jobs/filter-skills", json={"skills": rows,
                           "raw_jd_text": required + " " + optional + " Also JavaScript with MySQL."})
    assert response.status_code == 200
    data = response.json()["data"]
    assert [(i["skill_name"], i["importance"], i["original_context"]) for i in data["skills"]] == [
        ("JUnit", "MANDATORY", required), ("REST API", "MANDATORY", "")]
    assert [s["skill_name"] for s in data["excluded_skills"]] == ["SQL", "Java", "FastAPI"]


@pytest.mark.parametrize(("quote", "proposals", "expected"), [
    ("Use Spring Boot and Spring Security.", ["Spring", "Spring Boot", "Spring Security"], ["Spring Boot", "Spring Security"]),
    ("Require Spring Data JPA.", ["Spring", "Spring Data", "JPA"], ["JPA/Hibernate"]),
    ("Use Spring Data and Spring Data JPA.", ["Spring", "Spring Data", "Hibernate"], ["Spring Data", "JPA/Hibernate"]),
    ("Learn Spring Framework and SpringBoot.", ["Spring", "Spring Boot"], ["Spring", "Spring Boot"]),
    ("Learn Spring Boot and Spring.", ["Spring", "Spring Boot"], ["Spring", "Spring Boot"]),
    ("Code in React.js, using SQL Server.", ["JavaScript", "SQL", "React"], ["React"]),
    ("Use React.js with JS and write SQL on SQL Server.", ["React", "JavaScript", "SQL"], ["React", "JavaScript", "SQL"]),
])
def test_specific_technology_cannot_ground_an_inferred_parent(quote, proposals, expected):
    response = client.post("/api/v1/jobs/filter-skills", json={
        "skills": [proposal(name, quote) for name in proposals], "raw_jd_text": quote,
    })
    assert response.status_code == 200
    assert [item["skill_name"] for item in response.json()["data"]["skills"]] == expected


@pytest.mark.parametrize(("name", "projected"), [
    ("Java 17+", "Java"), ("Java 17/21", "Java"), ("Java (17)", "Java"), ("JDK", "Java"),
    ("JPA/Hibernate", "JPA/Hibernate"), ("Hibernate/JPA", "JPA/Hibernate"), ("Spring MockMvc", "MockMvc"),
    ("Java/Kotlin", None), ("PostgreSQL/MySQL", None), ("Java/Spring Boot", None),
    ("Java (Android)", None), ("FastAPI (Java)", None), ("SQL Server", None), ("Design Patterns", None),
])
def test_alias_and_specificity(name, projected):
    assert retrievable_skill_name(name) == projected


def filter_rows(text, rows):
    response = client.post("/api/v1/jobs/filter-skills", json={"raw_jd_text": text, "skills": rows})
    assert response.status_code == 200
    return response.json()["data"]


def test_nest_framework_is_direct_and_independent_from_typescript_or_rest():
    text = "Build REST APIs with Nest.js and TypeScript."
    result = filter_rows(text, [proposal(name, text) for name in ("REST API", "Nest.js", "TypeScript")])
    assert [skill["skill_name"] for skill in result["skills"]] == ["REST API", "NestJS", "TypeScript"]
    assert required_tags("NestJS") == ("nestjs",)
    assert not result["excluded_skills"]
    omitted = filter_rows(text, [proposal("TypeScript", text)])
    assert "NestJS" in {warning["skill_name"] for warning in omitted["review_warnings"]}
    alternatives = filter_rows("Require NestJS or Spring Boot.", [proposal(n, n) for n in ("NestJS", "Spring Boot")])
    group, other = [skill["alternative_group"] for skill in alternatives["skills"]]
    assert group and group == other


def test_issuing_jwts_in_a_nest_jd_keeps_the_actionable_quote():
    text = "We require NestJS. Issue JWTs for user login."
    result = filter_rows(text, [proposal("NestJS", "We require NestJS."), proposal("JWT", "Issue JWTs for user login.")])
    assert not result["excluded_skills"]
    jwt, = [skill for skill in result["skills"] if skill["skill_name"] == "JWT"]
    assert required_tags("JWT", context=jwt["original_context"]) == ("jwt_sign",)


@pytest.mark.parametrize("text", [
    "Bắt buộc Java 17 hoặc Python và PostgreSQL.",
    "Require Java or\nPython and PostgreSQL.",
    "Cần biết Java hay Python và PostgreSQL.",
])
def test_explicit_choices_survive_short_quotes_and_manual_reapproval(text):
    result = filter_rows(text, [proposal(name, name) for name in ("Java", "Python", "PostgreSQL")])
    java, python, pg = result["skills"]
    assert java["alternative_group"] == python["alternative_group"]
    assert java["alternative_group"] and pg["alternative_group"] is None
    assert java["original_context"] == text
    reapproved = filter_rows(text, list(reversed(result["skills"])))
    assert {s["skill_name"]: s["alternative_group"] for s in reapproved["skills"]} == {
        s["skill_name"]: s["alternative_group"] for s in result["skills"]}


def test_simple_conjunction_never_becomes_a_choice_even_with_client_group():
    text = "Required: Java and Python."
    rows = [dict(proposal(name, name), alternative_group="any-made-up") for name in ("Java", "Python")]
    assert all(s["alternative_group"] is None for s in filter_rows(text, rows)["skills"])


def test_explicit_one_of_list_and_independent_criterion():
    text = "One of: Java, Python, JavaScript. PostgreSQL is required."
    result = filter_rows(text, [proposal(n, n) for n in ("Java", "Python", "JavaScript", "PostgreSQL")])
    first, second, third, fourth = [s["alternative_group"] for s in result["skills"]]
    assert first and first == second == third and fourth is None


@pytest.mark.parametrize("text", [
    "Vị trí này không yêu cầu Docker.",
    "Docker experience is not required.",
    "No prior experience with Docker is required.",
    "No previous Docker experience is required.",
])
def test_negation_is_checked_outside_short_or_missing_citations(text):
    for quote in ("Docker", ""):
        result = filter_rows(text, [proposal("Docker", quote)])
        assert not result["skills"] and not result["review_warnings"]
        assert [s["skill_name"] for s in result["excluded_skills"]] == ["Docker"]


def test_model_omissions_and_contradictions_are_visible_and_grounded():
    text = "Bắt buộc Java và PostgreSQL. Ưu tiên Spring Boot. Không yêu cầu Docker."
    result = filter_rows(text, [proposal("Java", "Java"), proposal("Spring Boot", "Spring Boot")])
    assert [(s["skill_name"], s["importance"]) for s in result["skills"]] == [
        ("Java", "MANDATORY"), ("Spring Boot", "PREFERRED")]
    assert result["skills"][1]["original_context"] == "Ưu tiên Spring Boot."
    assert {s["skill_name"] for s in result["review_warnings"]} == {"PostgreSQL", "Spring Boot"}
    assert all(w["original_context"] in text and w["skill_name"] in w["original_context"]
               for w in result["review_warnings"])


def test_conflicting_cues_in_same_sentence_and_other_skill_groups():
    text = "Bắt buộc Java, Docker là điểm cộng. Không yêu cầu Python nhưng ưu tiên Spring Boot."
    result = filter_rows(text, [proposal(n, n) for n in ("Java", "Docker", "Python", "Spring Boot")])
    assert [(s["skill_name"], s["importance"]) for s in result["skills"]] == [
        ("Java", "MANDATORY"), ("Docker", "PREFERRED"), ("Spring Boot", "PREFERRED")]


def test_incomplete_or_unknown_choices_do_not_turn_one_member_into_a_requirement():
    known = filter_rows("Require Java or Python.", [proposal("Java", "Java")])
    assert not known["skills"]
    assert {w["skill_name"] for w in known["review_warnings"]} == {"Java", "Python"}
    text = "Require PostgreSQL and Java or Rust."
    unknown = filter_rows(text, [proposal(n, n) for n in ("PostgreSQL", "Java", "Rust")])
    assert [s["skill_name"] for s in unknown["skills"]] == ["PostgreSQL"]
    assert {w["skill_name"] for w in unknown["review_warnings"]} == {"Java"}


def test_kotlin_is_a_supported_alternative_beside_java():
    text = "Require PostgreSQL and Java or Kotlin."
    result = filter_rows(text, [proposal(name, name) for name in ("PostgreSQL", "Java", "Kotlin")])
    groups = {skill["skill_name"]: skill["alternative_group"] for skill in result["skills"]}
    assert groups["PostgreSQL"] is None
    assert groups["Java"] and groups["Java"] == groups["Kotlin"]


def test_model_pdf_line_wrap_is_restored_to_exact_source(monkeypatch):
    content = "Phát triển backend bằng Java\n17 hoặc Python."
    model_quote = content.replace("\n", " ")
    monkeypatch.setattr(gemini, "generate_json", lambda p, validate, schema:
                        validate([proposal("Java", model_quote), proposal("Python", model_quote)]))
    result = gemini.extract_skill_scope_from_jd("Backend", content)
    assert [s.skill_name for s in result.skills] == ["Java", "Python"]
    assert result.skills[0].alternative_group == result.skills[1].alternative_group
    assert result.skills[0].alternative_group and all(s.original_context == content for s in result.skills)


def test_deliberate_human_override_keeps_priority_while_negation_still_applies():
    response = client.post("/api/v1/jobs/filter-skills", json={
        "raw_jd_text": "Ưu tiên Spring Boot. Không yêu cầu Docker.",
        "skills": [proposal("Spring Boot", "Spring Boot"), proposal("Docker", "Docker")],
        "reviewed": True,
    })
    data = response.json()["data"]
    assert [(s["skill_name"], s["importance"]) for s in data["skills"]] == [("Spring Boot", "MANDATORY")]
    assert {w["skill_name"] for w in data["review_warnings"]} == {"Spring Boot"}
    assert {s["skill_name"] for s in data["excluded_skills"]} == {"Docker"}


def test_historical_mention_is_flagged_instead_of_counting_as_a_requirement():
    text = "Trước đây dùng Docker; vị trí này yêu cầu Java."
    result = filter_rows(text, [proposal("Java", "Java"), proposal("Docker", "Docker")])
    assert [s["skill_name"] for s in result["skills"]] == ["Java"]
    assert {w["skill_name"] for w in result["review_warnings"]} == {"Docker"}


def test_unrelated_requirement_with_opposite_polarity_does_not_bleed_across_but():
    text = "Không yêu cầu bằng đại học nhưng bắt buộc Java. Docker is required but no degree is required."
    result = filter_rows(text, [proposal(n, n) for n in ("Java", "Docker")])
    assert [(s["skill_name"], s["importance"]) for s in result["skills"]] == [
        ("Java", "MANDATORY"), ("Docker", "MANDATORY")]


def test_two_separate_choices_in_one_sentence_are_not_merged():
    text = "Use Java or Python, Flask or Django."
    result = filter_rows(text, [proposal(n, n) for n in ("Java", "Python", "Flask", "Django")])
    first, second, third, fourth = [s["alternative_group"] for s in result["skills"]]
    assert first and first == second and third and third == fourth and first != third


@pytest.mark.parametrize(("criterion", "options"), [
    ("Làm việc với một trong các CSDL: MySQL, PostgreSQL, Oracle, SQL Server...",
     ("MySQL", "PostgreSQL", "Oracle", "SQL Server")),
    ("Có kinh nghiệm thực tế với ít nhất 1 hệ quản trị cơ sở dữ liệu: MySQL, PostgreSQL hoặc Oracle.",
     ("MySQL", "PostgreSQL", "Oracle")),
    ("Know one of these databases: Oracle, MySQL, PostgreSQL.", ("Oracle", "MySQL", "PostgreSQL")),
    ("Know one of these databases:\nOracle, MySQL, PostgreSQL.", ("Oracle", "MySQL", "PostgreSQL")),
    ("Know one of these databases:\n- MySQL\n- PostgreSQL\n- Oracle", ("MySQL", "PostgreSQL", "Oracle")),
    ("Work with PostgreSQL, AcmeDB or MySQL.", ("PostgreSQL", "AcmeDB", "MySQL")),
    ("Experience with PostgreSQL/MySQL or Oracle.", ("PostgreSQL", "MySQL", "Oracle")),
])
def test_partial_database_choice_survives_extraction_omissions_and_reapproval(criterion, options):
    text = "Backend requires Java. " + criterion
    for proposals in (options, ["PostgreSQL"], []):
        result = filter_rows(text, [proposal("Java", "Java"), *[proposal(n, n) for n in proposals]])
        assert [s["skill_name"] for s in result["skills"]] == ["Java"]
        excluded, = result["excluded_skills"]
        assert excluded["skill_name"] == " hoặc ".join(options)
        assert "chưa tính vào độ phủ" in excluded["reason"]
        warning, = result["review_warnings"]
        assert warning["original_context"] == criterion


@pytest.mark.parametrize("criterion", [
    "Chọn một trong các CSDL: MySQL, PostgreSQL.",
    "Experience with PostgreSQL or MySQL.",
    "Có kinh nghiệm với ít nhất 1 hệ quản trị cơ sở dữ liệu: MySQL và PostgreSQL.",
])
def test_supported_database_choice_has_one_shared_criterion(criterion):
    text = criterion + " Redis is required."
    result = filter_rows(text, [proposal(n, n) for n in ("MySQL", "PostgreSQL", "Redis")])
    mysql, postgres, redis = result["skills"]
    assert mysql["alternative_group"] and mysql["alternative_group"] == postgres["alternative_group"]
    assert redis["alternative_group"] is None
    assert not result["excluded_skills"]


def test_revalidate_legacy_approved_database_groups_against_the_jd():
    wiinvent = "Làm việc với một trong các CSDL: MySQL, PostgreSQL, Oracle, SQL Server..."
    group_text = "Require MySQL or PostgreSQL."
    group = alternative_id(("MySQL", "PostgreSQL"))

    def row(name, quote, choice=None):
        return (name, "DATABASE", "MANDATORY", quote, choice)

    assert approved_choices_need_review([row("PostgreSQL", "PostgreSQL")], wiinvent)
    assert approved_choices_need_review([row("PostgreSQL", group_text)], group_text)
    assert approved_choices_need_review([row("PostgreSQL", group_text, group)], group_text)
    assert approved_choices_need_review([row("MySQL", group_text, group), row("PostgreSQL", group_text, "other")], group_text)
    assert not approved_choices_need_review([row(n, group_text, group) for n in ("MySQL", "PostgreSQL")], group_text)
    mixed = wiinvent + " PostgreSQL is required for analytics."
    assert not approved_choices_need_review([row("PostgreSQL", "PostgreSQL is required for analytics.")], mixed)
    assert not approved_choices_need_review([row("Java", "Java is required.")], wiinvent + " Java is required.")


def test_choices_in_ordinary_prose_do_not_create_excluded_technical_requirements():
    text = "Use Java. Work independently or collaboratively. Java services can be remote or onsite."
    result = filter_rows(text, [proposal("Java", "Use Java.")])
    assert [skill["skill_name"] for skill in result["skills"]] == ["Java"]
    assert not result["review_warnings"] and not result["excluded_skills"]


def test_every_named_technology_is_listed_but_at_most_twenty_are_scored(monkeypatch):
    names = list(gemini.retrievable_skill_names())[:25]
    others = [f"Library{number}" for number in range(10)]
    content = ". ".join(names + others)
    captured = {}

    def answer(prompt, validate, schema):
        captured["prompt"] = prompt
        return validate([proposal(name, name) for name in names + others])

    monkeypatch.setattr(gemini, "generate_json", answer)
    result = gemini.extract_skill_scope_from_jd("Fullstack", content)
    assert len(result.skills) <= gemini.MAX_SCORED_SKILLS
    assert {skill.skill_name for skill in result.excluded_skills} >= set(others)
    assert "liệt kê đủ mọi công nghệ" in captured["prompt"]
