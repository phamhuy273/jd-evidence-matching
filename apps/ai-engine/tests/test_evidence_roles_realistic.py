"""Shapes taken from real student repositories that earlier rules read too low or too high."""

import pytest

from engine.application.evidence.evidence_intent import evidence_role, role_satisfies
from engine.application.evidence.evidence_selection import select_evidence
from engine.application.evidence.evidence_signals import chunk_evidence_tags
from engine.application.jd.jd_requirements import source_mentions
from engine.application.jd.jd_skills import filter_jd_skills
from engine.chunking.core.enterprise import enterprise_chunks
from engine.contracts import SkillItem
from engine.infrastructure.purpose_query import Candidate


def roles(name, path, source, language):
    found = {}
    for chunk in enterprise_chunks(path, source, language):
        tags = chunk_evidence_tags(chunk)
        if name in {"React": "react" in tags, "JWT": "jwt" in tags, "REST API": "rest_server" in tags,
                    "Mockito": "mockito" in tags, "JUnit": "junit" in tags,
                    "Spring Security": "springsecurity" in tags} and \
                {"React": "react", "JWT": "jwt", "REST API": "rest_server", "Mockito": "mockito", "JUnit": "junit",
                 "Spring Security": "springsecurity"}[name] in tags:
            found[chunk["start_line"]] = evidence_role(name, path, chunk["chunk_type"], chunk["chunk_content"], tags)
    return set(found.values())


SECURITY = """package a;
import org.springframework.context.annotation.*;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.web.SecurityFilterChain;
@Configuration
public class SecurityConfig {
  @Bean
  SecurityFilterChain chain(HttpSecurity http) throws Exception {
    return http.authorizeHttpRequests(a -> a.requestMatchers("/login").permitAll().anyRequest().authenticated()).build();
  }
}
"""


def test_access_rules_implement_spring_security():
    assert "auth_configuration" in roles("Spring Security", "src/main/java/a/SecurityConfig.java", SECURITY, "java")
    assert role_satisfies("implementation", "auth_configuration")
    assert not role_satisfies("implementation", "configuration")


def test_react_component_with_state_is_more_than_hello_world():
    counter = ('import { useState } from "react";\nexport function Counter() {\n  const [n, setN] = useState(0);\n'
               '  return <button onClick={() => setN(n + 1)}>{n}</button>;\n}\n')
    hello = 'import React from "react";\nexport function App() {\n  return <h1>Hello World</h1>;\n}\n'
    assert "implementation" in roles("React", "src/Counter.tsx", counter, "typescript")
    assert "implementation" not in roles("React", "src/App.tsx", hello, "typescript")


def test_spring_jwt_encoder_signs_but_a_password_encoder_does_not():
    code = """package a;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.oauth2.jwt.*;
@Service
public class Tokens {
  private final JwtEncoder jwtEncoder;
  private final PasswordEncoder passwords;
  public String token(String user) {
    JwtClaimsSet claims = JwtClaimsSet.builder().subject(user).build();
    return jwtEncoder.encode(JwtEncoderParameters.from(claims)).getTokenValue();
  }
  public String hash(String raw) {
    return passwords.encode(raw);
  }
}
"""
    signed = {c["method_name"]: "jwt_sign" in chunk_evidence_tags(c)
              for c in enterprise_chunks("src/main/java/a/Tokens.java", code, "java") if c.get("method_name")}
    assert signed["token"] and not signed["hash"]


def test_chained_router_counts_as_an_api_and_a_constant_health_check_does_not():
    routes = ('import { Router } from "express";\nexport default Router()\n'
              '.get("/user", verifyToken, getUser)\n.post("/login", login)\n')
    health = ('import express from "express";\nconst app = express();\n'
              'app.get("/", (_, res) => {\n  res.json({ running: true });\n});\n')
    assert "implementation" in roles("REST API", "src/routes/auth.router.ts", routes, "typescript")
    assert "implementation" not in roles("REST API", "src/index.ts", health, "typescript")


def test_nested_test_classes_count_as_tests():
    code = """package a;
import org.junit.jupiter.api.*;
import org.mockito.*;
import static org.mockito.BDDMockito.given;
import static org.assertj.core.api.Assertions.assertThat;
class MemberServiceTest {
  @Mock private MemberRepository repository;
  @InjectMocks private MemberService service;
  @Nested
  class CheckUsername {
    @Test
    void taken() {
      given(repository.existsByUsername("a")).willReturn(true);
      assertThat(service.free("a")).isFalse();
    }
  }
}
"""
    path = "src/test/java/a/MemberServiceTest.java"
    assert "test" in roles("JUnit", path, code, "java")
    assert "test" in roles("Mockito", path, code, "java")


SOURCES = {"r": ("https://github.com/o/r", "a" * 40)}


def row(path, start, code, similarity):
    return Candidate("r", path, start, start + code.count("\n"), "AST_FUNCTION", code, similarity,
                     ["typescript", "source", "purpose:TypeScript:usage"], None, False)


BODY = "function total(rows: Row[]) {\n  let sum = 0;\n  for (const r of rows) sum += r.n;\n  return sum;\n}"


def _paths(rows, **extra):
    picked = select_evidence("TypeScript", "technology", rows, SOURCES, 0.35, **extra)
    hits = picked[0] if isinstance(picked, tuple) else picked
    return [hit["file_path"] for hit in hits]


def test_one_line_snippets_come_after_real_code():
    paths = _paths([row("src/a.ts", 1, "app.use(cors());", 0.8), row("src/b.ts", 1, BODY, 0.6)])
    assert paths[0] == "src/b.ts"


def test_a_snippet_shown_for_another_skill_gives_way_to_a_similar_one():
    rows = [row("src/a.ts", 1, BODY, 0.62), row("src/b.ts", 1, BODY.replace("total", "count"), 0.60)]
    assert _paths(rows)[0] == "src/a.ts"
    assert _paths(rows, used={("r", "src/a.ts", 1)})[0] == "src/b.ts"


@pytest.mark.parametrize(("text", "names"), [
    ("Thành thạo ít nhất một hệ quản trị cơ sở dữ liệu (MySQL hoặc PostgreSQL/Redis).", {"MySQL", "PostgreSQL", "Redis"}),
    ("Java or Kotlin/Python", {"Java", "Kotlin", "Python"}),
])
def test_a_slash_after_or_stays_in_the_same_choice(text, names):
    groups = {name: set(rows[0].alternatives) for name, rows in source_mentions(text).items()}
    assert groups == dict.fromkeys(names, names)


@pytest.mark.parametrize(("text", "expected"), [
    ("Phối hợp chặt chẽ với đội ngũ Frontend (ReactJS) để tích hợp API.", "OTHER_TEAM"),
    ("Work closely with the frontend team using React.", "OTHER_TEAM"),
    ("Phối hợp với đội Frontend, yêu cầu biết React.", "MANDATORY"),
    ("Xây dựng giao diện với React.", None),
])
def test_another_teams_technology_is_not_a_requirement(text, expected):
    assert [m.importance for m in source_mentions(text)["React"]] == [expected]


def test_other_team_technology_is_explained_and_names_are_never_whole_sentences():
    text = "Phối hợp chặt chẽ với đội ngũ Frontend (ReactJS) để tích hợp API."
    result = filter_jd_skills([SkillItem(skill_name="ReactJS", category="FRAMEWORK", importance="PREFERRED",
                                         original_context=text)], text)
    assert not result.skills and "nhóm khác" in result.excluded_skills[0].reason
    unknown = filter_jd_skills([], "Có kinh nghiệm với Java hoặc các ngôn ngữ tương đương khác trong ngành.")
    assert all(len(item.skill_name) < 60 for item in unknown.excluded_skills)


def test_a_starter_template_only_mentions_its_language():
    rows = [row("src/App.tsx", 3, "function App() {\n  return <p>Hello World</p>;\n}", 0.6),
            row("src/App.test.tsx", 1, BODY, 0.6), row("vite.config.ts", 1, BODY, 0.6)]
    assert select_evidence("TypeScript", "technology", rows, SOURCES, 0.35)[1] == "technology_only"
    rows.append(row("src/total.ts", 1, BODY, 0.5))
    hits, level = select_evidence("TypeScript", "technology", rows, SOURCES, 0.35)
    assert level == "intent_match" and hits[0]["file_path"] == "src/total.ts"


def test_a_slash_between_relational_databases_means_either():
    def groups(text):
        return {name: set(rows[0].alternatives) for name, rows in source_mentions(text).items()}
    either = {"MySQL", "PostgreSQL"}
    assert groups("Kinh nghiệm với Spring Data JPA và hệ quản trị CSDL MySQL/PostgreSQL.")["MySQL"] == either
    assert groups("Thành thạo cơ sở dữ liệu quan hệ PostgreSQL/MySQL.") == {"MySQL": either, "PostgreSQL": either}
    assert not any(groups("Thành thạo JavaScript/TypeScript.").values())
    assert not any(groups("Thành thạo MySQL và PostgreSQL.").values())


def test_next_pages_api_handlers_are_rest_endpoints():
    from engine.application.evidence.evidence_web import http_roles
    code = "export default async function handler(req, res) {\n  const teams = await getTeams(req.user);\n  res.status(200).json({ data: teams });\n}"
    assert "rest_server" in http_roles("pages/api/teams/index.ts", "typescript", code, "")
    assert "rest_server" not in http_roles("lib/teams.ts", "typescript", code, "")


def test_typescript_logic_answers_an_implementation_request():
    from engine.application.evidence.evidence_intent import evidence_role
    logic = "export const send = async (r: Request) => {\n  const c = client();\n  if (!c) {\n    return;\n  }\n  await c.report(r);\n};"
    def role(kind, code, path="lib/audit.ts"):
        return evidence_role("TypeScript", path, kind, code, (), intent="implementation")
    assert role("AST_ARROW_FUNCTION", logic) == "implementation"
    assert role("AST_TYPES", "type Request = {\n  a: string;\n  b: string;\n};") != "implementation"
    assert role("AST_ARROW_FUNCTION", logic, "vite.config.ts") != "implementation"
