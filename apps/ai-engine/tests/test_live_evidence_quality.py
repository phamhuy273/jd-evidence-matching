"""Opt-in acceptance tests on pinned public source, real pgvector and local BGE-M3.

Set RUN_LIVE_RETRIEVAL=1 and run pytest -q -s tests/test_live_evidence_quality.py.
The database must have the application migrations. Each fixture rolls back its index
and any temporary JD, candidate and assessment after checking the pinned source.
"""

import os
import re
from contextlib import nullcontext
from typing import NamedTuple
from urllib.parse import quote

import pytest
from psycopg.types.json import Jsonb

from engine.application.workflows import recruiting
from engine.application.evidence.evidence_scope import extensions_for_tags, required_tags
from engine.application.workflows.indexing import enterprise_index_version, index_snapshot
from engine.application.jd.jd_skills import filter_jd_skills
from engine.application.workflows.recruiting import skill_query
from engine.application.evidence.scoring import MIN_SIMILARITY, skill_score
from engine.contracts import SkillItem
from engine.infrastructure import postgres, recruiting_store
from engine.infrastructure.github import fetch_repo_files
from engine.infrastructure.ollama import embed, embedding_fingerprint
from .purpose_retrieval_cases import AUDITED, AUDITED_CASES, OTHER_CASES


pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_RETRIEVAL") != "1",
    reason="Requires GitHub, migrated PostgreSQL/pgvector and a BGE-M3 embedding service.",
)

PINS = {
    "phamhuy273/jd-evidence-matching": "fc9a4f0b770be16e59146491036f89cd089eac7d",
    "phamhuy273/traceboard": "018345dd6959f0d3d609b4105f009c06f796b863",
    "phamhuy273/se347-smart-travel-planner": "4687be2911928ba7ac144b19081dc5839701b760",
    "phamhuy273/thesishub": "eb146d4f11561d551e0da9fef1a2e77fbe6e9e02",
    "spring-guides/gs-securing-web": "0f515e06bb91b33df58be3f2ea739c6d486718cb",
    "angel-raa/spring-security-jwt-authentication-and-authorization": "f6670a91711b6852123fa9b98c6b81a0b3d6b7a7",
    "spring-guides/gs-accessing-data-mysql": "030388341cf1ec0b1b21fde15801f9d26fb27748",
    "spring-guides/gs-messaging-redis": "e5cfc4826a339c159213350a35280e344c3419e3",
    "typeorm/typescript-example": "42dfd057b9b06f510616c65c3050cf561c884523",
    "notiz-dev/nestjs-prisma-starter": "225e5a906865df237a681c1ad228a3ecf2909326",
}


class Case(NamedTuple):
    skill: str
    category: str
    context: str
    # At least one hit must contain a hand-checked implementation witness in its cited range.
    # None denotes a known-absent technology at this commit.
    witness_path: str | None = None
    witness_code: str | None = None
    # Every returned path must be compatible, including hits outside the labeled references.
    allowed_path: str | None = None
    # Secondary, source-inspected usages are reported separately from the primary witness.
    supporting_code: str | None = None


CASES = {
    "phamhuy273/se347-smart-travel-planner": [
        Case("NestJS", "FRAMEWORK", "Build the backend with NestJS.",
             r"^backend/src/.*\.ts$", r"@(?:Controller|Module|Injectable|UseGuards|Get|Post|Put|Patch|Delete)\s*\(|"
             r"NestFactory\.create\s*\(|JwtModule\.register(?:Async)?\s*\(|this\.jwtService\.(?:sign|verify)(?:Async)?\s*\(",
             r"^backend/src/.*\.ts$"),
        Case("JWT", "SECURITY", "Phát hành token JWT cho người dùng khi đăng nhập.",
             r"^backend/src/modules/auth/auth\.service\.ts$", r"\bthis\.jwtService\.signAsync\s*\(",
             r"^backend/src/.*\.ts$"),
        Case("JWT", "SECURITY", "Sign JWTs for integration tests.",
             r"^backend/test/.*\.ts$", r"\bjwt\.sign\s*\(", r"^backend/test/.*\.ts$"),
        Case("Java", "LANGUAGE", "Xây dựng dịch vụ backend bằng Java."),
    ],
    "phamhuy273/traceboard": [
        Case("NestJS", "FRAMEWORK", "Build the backend with NestJS."),
        Case("Java", "LANGUAGE", "Xây dựng ứng dụng backend bằng Java."),
        Case("Spring Boot", "FRAMEWORK", "Dùng Spring Boot xây dựng dịch vụ REST."),
        Case("JPA/Hibernate", "FRAMEWORK", "Ánh xạ thực thể và lưu dữ liệu bằng JPA/Hibernate."),
        Case("JUnit", "TESTING", "Viết kiểm thử backend bằng JUnit."),
        Case("FastAPI", "FRAMEWORK", "Khai báo và đăng ký API endpoint bằng FastAPI.",
             r"^backend/app/(api/v1/.*|main)\.py$",
             r"(?:APIRouter|FastAPI)\s*\(|@\w+\.(?:get|post|patch|put|delete)\s*\(|\bDepends\(",
             r"\.py$", r"\braise HTTPException\s*\(|\b(?:app|api_v1_router)\.include_router\("),
        Case("Docker", "DEVOPS", "Đóng gói và chạy ứng dụng bằng Docker Compose.",
             r"(?:^|/)(?:Dockerfile|docker-compose\.yml|compose\.aws\.yml)$",
             r"(?m)^\s*(?:FROM |services:|build:|image:)",
             r"(?:^|/)(?:Dockerfile|docker-compose\.yml|compose\.aws\.yml)$"),
        Case("PostgreSQL", "DATABASE", "Kết nối PostgreSQL và lưu dữ liệu JSONB.",
             r"(?:backend/.*\.py|(?:.*\/)?(?:docker-compose|compose\.aws)\.yml)$",
             r"(?i)\b(?:postgresql(?:\+asyncpg)?(?:[:./])|postgres:\d|JSONB\b|on_conflict_do_(?:nothing|update)\b)",
             r"\.(?:py|ya?ml|sql)$", r"\bmapped_column\(PG_UUID\(as_uuid=True\)"),
        Case("TypeScript", "LANGUAGE", "Phát triển ứng dụng và kiểu dữ liệu bằng TypeScript.",
             r"^frontend/.*\.tsx?$", r"\b(?:interface\s+\w+|type\s+\w+\s*=|(?:import|export) type\b)|:\s*(?:string|number|boolean|Promise<)\b",
             r"\.tsx?$"),
    ],
    "phamhuy273/thesishub": [
        Case("Spring Boot", "FRAMEWORK", "Khởi động ứng dụng Spring Boot.",
             r"/ThesishubApplication\.java$", r"SpringApplication\.run\s*\(|@SpringBootApplication\b",
             r"\.java$", r"@SpringBootTest\b|\bimplements\s+CommandLineRunner\b"),
        Case("JUnit", "TESTING", "Viết kiểm thử tự động bằng JUnit.",
             r"/src/test/java/.*\.java$", r"@(?:ParameterizedTest|Test)\b", r"/src/test/java/.*\.java$",
             r"@(?:BeforeEach|AfterEach|BeforeAll|AfterAll)\b"),
        Case("JPA/Hibernate", "FRAMEWORK", "Viết repository Spring Data JPA cho các thực thể dữ liệu.",
             r"/repository/[^/]+Repository\.java$", r"extends\s+JpaRepository\s*<", r"\.java$",
             r"@(?:Entity|Table|Id|Column|JoinColumn|OneToMany|ManyToOne|OneToOne|ManyToMany|GeneratedValue|MappedSuperclass)\b|\bEntityManager\s+em\b"),
        Case("REST API", "API", "Build HTTP REST APIs in Java using Spring Boot and write integration tests with JUnit and Spring MockMvc.",
             r"/controller/DeTaiController\.java$", r"@(?:Get|Post|Put|Patch|Delete)Mapping\b",
             r"/src/main/java/.*?/controller/[^/]+\.java$", r"@RestController\b|@RequestMapping\s*\("),
    ],
    "spring-guides/gs-securing-web": [
        Case("Spring Security", "FRAMEWORK", "Cấu hình xác thực và SecurityFilterChain cho HTTP.",
             r"/WebSecurityConfig\.java$", r"\bSecurityFilterChain\b|\bHttpSecurity\b", r"\.java$",
             r"@EnableWebSecurity\b|\b(?:PasswordEncoder|BCryptPasswordEncoder|UserDetailsService)\b"),
        Case("MockMvc", "TESTING", "Kiểm thử quyền truy cập trang web bằng MockMvc và giả lập request.",
             r"/SecuringWebApplicationTests\.java$", r"mockMvc\.perform\s*\(", r"/src/test/java/.*\.java$",
             r"@AutoConfigureMockMvc\b|\bMockMvc\s+mockMvc\b"),
        Case("HTML", "LANGUAGE", "Viết trang HTML và biểu mẫu đăng nhập.",
             r"/resources/templates/(?:hello|home|login)\.html$", r"(?i)<(?:html|form|body|h1|input)\b",
             r"\.html?$"),
        Case("Thymeleaf", "FRAMEWORK", "Dùng Thymeleaf để render form và liên kết trong template.",
             r"/resources/templates/(?:hello|home|login)\.html$", r'\bth:(?:action|href|if|inline|remove)="',
             r"\.html?$"),
        Case("FastAPI", "FRAMEWORK", "Dùng FastAPI để phục vụ các HTTP endpoint."),
        Case("Docker", "DEVOPS", "Đóng gói ứng dụng web thành Docker image."),
        Case("JWT", "SECURITY", "Phát hành và xác minh token JWT cho phiên đăng nhập."),
    ],
    "angel-raa/spring-security-jwt-authentication-and-authorization": [
        Case("JWT", "SECURITY", "Phát hành và xác minh token JWT cho phiên đăng nhập.",
             r"/jwt/JwtTokenService\.java$", r"\bJwts\.(?:builder|parserBuilder)\s*\(|\.parseClaimsJws\s*\(",
             r"\.java$"),
    ],
}


@pytest.fixture(scope="module")
def snapshot(request):
    repo = request.param
    sha = PINS[repo]
    owner, project = repo.split("/")
    url = f"https://github.com/{repo}"

    # This download is independent of indexed database content and its line metadata.
    sources = {src["file_path"]: src["content"].splitlines()
               for src in fetch_repo_files(owner, project, sha, include_project_files=True)}
    with postgres.connect() as conn, conn.cursor() as cur:
        try:
            repo_id = index_snapshot(cur, owner, project, sha, url, enterprise=True)
            cur.execute("SELECT repo_url,commit_hash,pipeline_version FROM repositories WHERE id=%s", (repo_id,))
            fingerprint = embedding_fingerprint()
            assert fingerprint is not None
            assert cur.fetchone() == (url, sha, enterprise_index_version(fingerprint))
            yield cur, repo_id, sources, repo
        finally:
            conn.rollback()


def assert_cited_span(path, start, end, snippet, sources):
    assert path in sources, path
    lines = sources[path]
    assert 1 <= start <= end <= len(lines), (path, start, end)
    cited = lines[start - 1:end]
    actual = snippet.splitlines()
    assert snippet.strip() and len(actual) == len(cited), (path, start, end)
    # AST nodes and token windows can start/end within the first/last line.
    if len(cited) == 1:
        assert actual[0] in cited[0], (path, start)
    else:
        assert cited[0].endswith(actual[0]), (path, start)
        assert cited[1:-1] == actual[1:-1], (path, start, end)
        assert cited[-1].startswith(actual[-1]), (path, end)


@pytest.mark.parametrize("snapshot", ["phamhuy273/se347-smart-travel-planner"], indirect=True, scope="module")
def test_smart_travel_nest_routes_include_handler_and_rank_on_real_query(snapshot):
    cur, repo_id, sources, _ = snapshot
    # Independent reference for the seven hand-inspected controllers at this pinned commit.
    # Its handlers use two-space method indentation and a closing brace at that same level.
    routes = {}
    for path, lines in sources.items():
        if path.startswith("backend/src/") and path.endswith(".controller.ts"):
            starts = [i for i, line in enumerate(lines) if re.match(r"^  @(Get|Post|Patch|Put|Delete)\(", line)]
            routes[path] = [(i + 1, next(j + 1 for j in range(i + 1, len(lines)) if lines[j] == "  }"))
                            for i in starts]
    assert len(routes) == 7 and sum(map(len, routes.values())) == 34
    cur.execute("""SELECT file_path,start_line,end_line,chunk_content FROM code_chunks
                   WHERE repo_id=%s AND 'rest_server'=ANY(evidence_tags)""", (repo_id,))
    rows = cur.fetchall()
    for path, refs in routes.items():
        for first, last in refs:
            assert any(p == path and start <= first and end >= last for p, start, end, _ in rows), (path, first, last)

    role = required_tags("REST API", "API", "Build REST APIs with NestJS.")
    vector, = embed([skill_query("REST API", "API", "Build REST APIs with NestJS.")])
    hits = postgres.nearest_source_chunks(cur, [repo_id], vector, MIN_SIMILARITY, tags=role)
    assert len(hits) == 5
    for _, path, start, end, _, snippet, _ in hits:
        assert_cited_span(path, start, end, snippet, sources)
        assert any(start <= first and end >= last for first, last in routes.get(path, [])), (path, start, end)
    print("Smart Travel | complete routed methods=34/34 | verified REST handlers in top five=5/5")


@pytest.mark.parametrize("snapshot", list(PINS), indirect=True, scope="module")
def test_all_indexed_chunks_match_the_pinned_source(snapshot):
    cur, repo_id, sources, repo = snapshot
    cur.execute("""SELECT file_path,start_line,end_line,chunk_content FROM code_chunks
                   WHERE repo_id=%s ORDER BY file_path,start_line,end_line,id""", (repo_id,))
    checked = 0
    for path, start, end, snippet in cur:
        assert_cited_span(path, start, end, snippet, sources)
        checked += 1
    assert checked > 0
    print(f"{repo}@{PINS[repo][:12]} | all indexed source spans verified={checked}")


@pytest.mark.parametrize("snapshot", ["phamhuy273/thesishub"], indirect=True, scope="module")
def test_spring_boot_runner_marks_the_cited_implementation(snapshot):
    cur, repo_id, sources, _ = snapshot
    path = "src/backend/src/main/java/vn/edu/uit/se100/thesishub/config/DataInitializer.java"
    cur.execute("""SELECT start_line,end_line,chunk_content,evidence_tags FROM code_chunks
                   WHERE repo_id=%s AND file_path=%s ORDER BY start_line""", (repo_id, path))
    rows = cur.fetchall()
    declaration, = [row for row in rows if "implements CommandLineRunner" in row[2]]
    start, end, snippet, tags = declaration
    assert_cited_span(path, start, end, snippet, sources)
    assert "springboot" in tags
    fields = [row for row in rows if row[0] in (16, 17, 18, 19)]
    assert fields and all("springboot" not in row[3] for row in fields)


@pytest.mark.parametrize(
    ("snapshot", "case"),
    [pytest.param(repo, case, id=f"{repo.split('/')[-1]}-{case.skill.replace('/', '-')}")
     for repo, cases in CASES.items() for case in cases],
    indirect=["snapshot"],
    scope="module",
)
def test_pinned_evidence(snapshot, case):
    cur, repo_id, sources, repo = snapshot
    vector, = embed([skill_query(case.skill, case.category, case.context)])
    hits = postgres.nearest_source_chunks(cur, [repo_id], vector, MIN_SIMILARITY,
                                          tags=required_tags(case.skill, case.category, case.context))
    assert len(hits) <= 5
    similarities = [row[-1] for row in hits]
    assert all(MIN_SIMILARITY <= value <= 1 for value in similarities)
    assert similarities == sorted(similarities, reverse=True)
    assert len({row[5] for row in hits}) == len(hits), "duplicate source text in top 5"
    reference_ranks = []
    supporting_ranks = []
    language_only_ranks = []
    unverified = []
    for rank, (rid, path, start, end, kind, snippet, _) in enumerate(hits, 1):
        assert rid == repo_id and kind != "PROJECT_CONTEXT"
        assert_cited_span(path, start, end, snippet, sources)
        if case.allowed_path:
            assert re.search(case.allowed_path, path), (case.skill, path)
        if case.witness_path and re.search(case.witness_path, path) and re.search(case.witness_code, snippet):
            reference_ranks.append(rank)
        elif case.supporting_code and re.search(case.supporting_code, snippet):
            supporting_ranks.append(rank)
        elif case.skill == "TypeScript" and path.endswith((".ts", ".tsx")):
            # JSX and plain JS syntax are valid in .tsx, but cannot prove use of TypeScript types.
            language_only_ranks.append(rank)
        else:
            unverified.append((rank, path, start, end))

    score = skill_score([{"similarity": value} for value in similarities])
    expected_score = round(100 * sum(similarities) / len(hits), 2) if hits else 0
    assert score == pytest.approx(expected_score, abs=0.005)
    print(f"{repo} | {case.skill} | hits={len(hits)} | score={score:.2f} | "
          f"reference_ranks={reference_ranks} | supporting={supporting_ranks} | "
          f"source_language_only={language_only_ranks} | unverified={unverified}")
    if case.witness_path:
        assert reference_ranks, f"No known reference in top 5: {[(row[1], row[2], row[3]) for row in hits]}"
        assert not unverified, f"Unverified evidence in top 5: {unverified}"
    else:
        assert not hits and score == 0, (case.skill, [(row[1], row[2], row[3]) for row in hits])


# Independent references checked in the pinned original files. Each returned citation
# must cover at least one such witness; negative controls request a different driver/ORM.
ENTERPRISE_REFERENCES = {
    "spring-guides/gs-accessing-data-mysql": {
        "MySQL": {
            "complete/src/main/resources/application.properties": [r"spring\.datasource\.url=jdbc:mysql:"],
            "complete/compose.yaml": [r"image:\s*['\"]?mysql:"],
            "initial/compose.yaml": [r"image:\s*['\"]?mysql:"],
        },
        "Redis": {},
    },
    "spring-guides/gs-messaging-redis": {
        "Redis": {
            "complete/src/main/java/com/example/messagingredis/MessagingRedisApplication.java":
                [r"template\.convertAndSend\s*\("],
            "complete/compose.yaml": [r"image:\s*['\"]?redis:"],
            "initial/compose.yaml": [r"image:\s*['\"]?redis:"],
        },
        "MySQL": {},
    },
    "typeorm/typescript-example": {
        "TypeORM": {
            "src/data-source.ts": [r"new DataSource\s*\("],
            "src/entity/Post.ts": [r"@Entity\s*\("],
            "src/entity/Category.ts": [r"@Entity\s*\("],
        },
        "Prisma": {},
    },
    "notiz-dev/nestjs-prisma-starter": {
        "Prisma": {
            "prisma/schema.prisma": [r'\bprovider\s*=\s*"(?:postgresql|prisma-client-js)"', r"\bmodel (?:Post|User) \{"],
            "prisma/seed.ts": [r"\bnew PrismaClient\s*\(", r"\bprisma\.(?:(?:post|user)\.\w+|\$disconnect)\s*\("],
            "src/auth/auth.service.ts": [r"\bthis\.prisma\.user\.(?:create|findUnique)\("],
            "src/posts/posts.resolver.ts": [r"\bthis\.prisma\.post\.(?:create|findMany|count|findUnique)\("],
            "src/users/users.resolver.ts": [r"\bthis\.prisma\.user\.findUnique\("],
            "src/users/users.service.ts": [r"\bthis\.prisma\.user\.update\("],
        },
        "Node.js": {"package.json": [r'"start:prod"\s*:\s*"node dist/main"']},
        "TypeORM": {},
    },
}
REQUIREMENTS = {
    "MySQL": ("DATABASE", "Connect the application to a MySQL database."),
    "Redis": ("DATABASE", "Publish messages to Redis from the backend."),
    "TypeORM": ("FRAMEWORK", "Map database entities with TypeORM."),
    "Prisma": ("FRAMEWORK", "Define database models and access data with Prisma."),
    "Node.js": ("RUNTIME", "Run the production application with Node.js."),
}


def evaluate_pinned_jd(snapshot, monkeypatch, jd, proposals):
    cur, repo_id, _, repo = snapshot
    url, sha = f"https://github.com/{repo}", PINS[repo]
    reviewed = filter_jd_skills(proposals, jd, reviewed=True)
    excluded = [skill.model_dump() for skill in reviewed.excluded_skills]
    job_id, = cur.execute("""INSERT INTO job_descriptions(title,domain,raw_content,status,revision,excluded_skills)
                          VALUES ('Acceptance','Backend',%s,'APPROVED',1,%s) RETURNING id""", (jd, Jsonb(excluded))).fetchone()
    for skill in reviewed.skills:
        cur.execute("""INSERT INTO required_skills(jd_id,skill_name,category,original_context,importance,alternative_group)
                       VALUES (%s,%s,%s,%s,%s,%s)""",
                    (job_id, skill.skill_name, skill.category, skill.original_context, skill.importance, skill.alternative_group))
    candidate_id, (linked_repo,) = recruiting_store.add_candidate(cur, job_id, "Acceptance", None, [(url, sha)])
    cur.execute("UPDATE candidate_repositories SET repo_id=%s,status='COMPLETED' WHERE id=%s", (repo_id, linked_repo))
    # Reuse the fixture transaction across evaluate's independent connection contexts.
    # The SQL, embeddings, filtering, scoring and stored result all use production code.
    monkeypatch.setattr(postgres, "connect", lambda: nullcontext(cur.connection))
    recruiting.evaluate(job_id, 1, candidate_id, lambda _: None)
    details, = cur.execute("SELECT skills_detail FROM evaluation_results WHERE candidate_id=%s", (candidate_id,)).fetchone()
    return job_id, details


def compare_purpose(snapshot, case, result):
    """Compare query-aware selection to direct-tag + cosine alone on this same index."""
    cur, repo_id, sources, repo = snapshot
    assert result["original_context"] == case.excerpt
    tags = required_tags(case.name, case.category, case.excerpt)
    if repo == AUDITED and case.name == "Spring Boot":
        # In the audited v9 result "phát triển hệ thống backend" used the general Boot tag.
        tags = ("springboot",)
    vector, = embed([skill_query(case.name, case.category, case.excerpt)])
    pool = postgres.nearest_source_chunks(cur, [repo_id], vector, -1.0, 1000 if repo == AUDITED else 5,
                                         extensions=extensions_for_tags(tags), tags=tags)
    before = [row for row in pool[:5] if row[-1] >= MIN_SIMILARITY] or pool[:1]
    old_ranks = [rank for rank, (_, path, _, _, _, code, _) in enumerate(before, 1) if case.matches(path, code)]
    pool_ranks = [rank for rank, (_, path, _, _, _, code, _) in enumerate(pool, 1) if case.matches(path, code)]
    hits = result["evidence"]
    new_ranks = [rank for rank, hit in enumerate(hits, 1) if case.matches(hit["file_path"], hit["code_snippet"])]
    print(f"PURPOSE {repo} | {case.name} | {case.excerpt} | "
          f"cosine={old_ranks}/{len(before)} | new={new_ranks}/{len(hits)} | cosine-pool={pool_ranks} | "
          f"level={result.get('evidence_level')} | returned="
          f"{[(h['file_path'], h['start_line'], h['end_line'], h.get('evidence_role')) for h in hits]}")
    assert len(hits) <= 5 and len({h["code_snippet"] for h in hits}) == len(hits)
    for hit in hits:
        path, first, last = hit["file_path"], hit["start_line"], hit["end_line"]
        assert_cited_span(path, first, last, hit["code_snippet"], sources)
        assert hit["source_url"] == f"https://github.com/{repo}/blob/{PINS[repo]}/{quote(path)}#L{first}-L{last}"
    assert result["evidence_level"] == case.expected_level
    if case.expected_level == "intent_match":
        assert new_ranks and new_ranks[0] <= (old_ranks or [5])[0], "No reference or first reference regressed."
    elif case.expected_level == "none":
        assert not hits and not before and result["score"] == 0
    else:
        assert hits and not new_ranks
    return hits, new_ranks


@pytest.fixture(scope="module")
def audited_details(snapshot):
    jd = "\n".join(dict.fromkeys(c.excerpt for c in AUDITED_CASES))
    proposals = [SkillItem(skill_name=c.name, category=c.category, original_context=c.excerpt) for c in AUDITED_CASES]
    with pytest.MonkeyPatch.context() as patch:
        _, details = evaluate_pinned_jd(snapshot, patch, jd, proposals)
    by_name = {item["skill_name"]: item for item in details}
    assert set(by_name) == {case.name for case in AUDITED_CASES}
    return by_name


@pytest.mark.parametrize(("snapshot", "case"),
                         [pytest.param(AUDITED, case, id=case.name) for case in AUDITED_CASES],
                         indirect=["snapshot"], scope="module")
def test_enterprise_purpose_for_audited_java_jd(snapshot, case, audited_details):
    hits, ranks = compare_purpose(snapshot, case, audited_details[case.name])
    if case.name in ("Java", "Spring Boot"):
        assert ranks[0] == 1 and len(ranks) == 2
        assert {hits[rank - 1]["file_path"].rsplit("/", 1)[-1] for rank in ranks} == {
            "JobService.java", "MatchingService.java",
        }
        assert not any("void contextLoads()" in h["code_snippet"] for h in hits)
    if case.name == "Spring Boot":
        for rank in ranks:
            anchor = hits[rank - 1]["framework_anchor"]
            path, start, end = anchor["file_path"], anchor["start_line"], anchor["end_line"]
            assert path.endswith("/BackendServiceApplication.java")
            assert anchor["source_url"] == f"https://github.com/{AUDITED}/blob/{PINS[AUDITED]}/{path}#L{start}-L{end}"
            anchor_lines = snapshot[2][path][start - 1:end]
            assert any("@SpringBootApplication" in line or "SpringApplication.run(" in line for line in anchor_lines)
    if case.name == "REST API":
        assert len(ranks) >= 4
        assert hits[0]["file_path"].endswith(".java")
    if case.name == "JPA/Hibernate":
        assert {h["evidence_role"] for h in hits} <= {"query_definition", "mapping"}
        assert all(re.search(r"JpaRepository|@(?:Entity|Table|Column|Id)\b", h["code_snippet"]) for h in hits)


@pytest.mark.parametrize(
    ("snapshot", "case"),
    [pytest.param(repo, case, id=f"{repo.split('/')[-1]}-{i}-{case.name}") for i, (repo, case) in enumerate(OTHER_CASES)],
    indirect=["snapshot"], scope="module",
)
def test_enterprise_purpose_across_other_skills(snapshot, case, monkeypatch):
    proposal = SkillItem(skill_name=case.name, category=case.category, original_context=case.excerpt)
    _, (result,) = evaluate_pinned_jd(snapshot, monkeypatch, case.excerpt, [proposal])
    hits, ranks = compare_purpose(snapshot, case, result)
    if case.expected_level == "intent_match":
        assert len(ranks) == len(hits), "A returned citation did not cover a hand-checked operation."
    if case.expected_level == "technology_only" and case.name == "Node.js":
        assert [(h["file_path"], h["evidence_role"]) for h in hits] == [("package.json", "startup")]
        assert "node dist/main" in hits[0]["code_snippet"]
    if case.expected_level == "technology_only" and case.name == "MySQL":
        refs = ENTERPRISE_REFERENCES[snapshot[3]][case.name]
        assert all(any(re.search(pattern, hit["code_snippet"]) for pattern in refs.get(hit["file_path"], ()))
                   for hit in hits)


@pytest.mark.parametrize("snapshot", list(ENTERPRISE_REFERENCES), indirect=True, scope="module")
def test_enterprise_new_technology_evidence(snapshot, monkeypatch):
    _, _, sources, repo = snapshot
    references = ENTERPRISE_REFERENCES[repo]
    url, sha = f"https://github.com/{repo}", PINS[repo]
    jd = "\n".join(REQUIREMENTS[name][1] for name in references)
    proposals = [SkillItem(skill_name=name, category=REQUIREMENTS[name][0], original_context=REQUIREMENTS[name][1])
                 for name in references]
    _, details = evaluate_pinned_jd(snapshot, monkeypatch, jd, proposals)
    assert {item["skill_name"] for item in details} == set(references)
    for item in details:
        name, hits = item["skill_name"], item["evidence"]
        expected = references[name]
        assert item["match_basis"] == "direct"
        assert item["missing_mandatory"] == (not expected)
        assert bool(hits) == bool(expected) and len(hits) <= 5, (name, hits)
        assert len({hit["code_snippet"] for hit in hits}) == len(hits)
        similarities = [hit["similarity"] for hit in hits]
        # The enterprise selector now orders by suitability for the requested task.
        # Cosines are still measured, thresholded and averaged for the citations it exposes.
        assert all(-1 <= value <= 1 for value in similarities)
        for hit in hits:
            path, start, end = hit["file_path"], hit["start_line"], hit["end_line"]
            code = hit["code_snippet"]
            assert_cited_span(path, start, end, code, sources)
            assert any(re.search(pattern, code) for pattern in expected.get(path, ())), (name, path, start, end)
            assert hit["source_url"] == f"{url}/blob/{sha}/{quote(path)}#L{start}-L{end}"
            assert hit["technology_only"] == (hit["similarity"] < MIN_SIMILARITY)
        if hits and hits[0]["technology_only"]:
            assert len(hits) == 1 and item["score"] == 0
        else:
            assert all(not hit["technology_only"] for hit in hits)
            assert item["score"] == pytest.approx(100 * sum(similarities) / len(hits) if hits else 0, abs=0.005)
        print(f"{repo} | {name} | witnesses={len(hits)} | score={item['score']} | "
              f"citations={[(h['file_path'], h['start_line'], h['end_line']) for h in hits]}")


@pytest.mark.parametrize("snapshot", ["spring-guides/gs-accessing-data-mysql"], indirect=True, scope="module")
def test_enterprise_rankings_for_jd_database_alternatives(snapshot, monkeypatch):
    mandatory = "Require MySQL or PostgreSQL."
    preferred = "Redis is preferred."
    manual = "For reporting, require PostgreSQL or Oracle."
    jd = "\n".join([mandatory, preferred, manual])
    proposals = [SkillItem(skill_name=name, category="DATABASE", original_context=sentence, importance=priority)
                 for name, sentence, priority in [("MySQL", mandatory, "MANDATORY"), ("PostgreSQL", mandatory, "MANDATORY"),
                                                  ("Redis", preferred, "PREFERRED"), ("Oracle", manual, "MANDATORY")]]
    job_id, details = evaluate_pinned_jd(snapshot, monkeypatch, jd, proposals)
    by_name = {skill["skill_name"]: skill for skill in details}
    assert set(by_name) == {"MySQL", "PostgreSQL", "Redis"}
    assert by_name["MySQL"]["alternative_group"]
    assert by_name["MySQL"]["alternative_group"] == by_name["PostgreSQL"]["alternative_group"]
    assert by_name["Redis"]["importance"] == "PREFERRED" and by_name["Redis"]["alternative_group"] is None
    assert by_name["MySQL"]["evidence"] and not by_name["PostgreSQL"]["evidence"] and not by_name["Redis"]["evidence"]
    assert not any(skill["missing_mandatory"] for skill in details)
    cur, _, _, _ = snapshot
    (result,), stale = recruiting_store.rankings(cur, job_id)
    assert stale == 0 and result["rank"] == 1
    assert (result["mandatory_covered"], result["mandatory_total"]) == (1, 1)
    assert (result["preferred_covered"], result["preferred_total"]) == (0, 1)
    assert result["coverage_score"] == 70
    manual_group, = result["excluded_skills"]
    assert "Oracle" in manual_group["skill_name"] and "PostgreSQL" in manual_group["skill_name"]
    print("Spring MySQL | MySQL or PostgreSQL=1/1 | preferred Redis=0/1 | coverage=70 | PostgreSQL or Oracle=manual")


@pytest.mark.parametrize("snapshot", ["spring-guides/gs-accessing-data-mysql"], indirect=True, scope="module")
def test_enterprise_technology_only_score_with_real_vectors(snapshot, monkeypatch):
    # Move only the acceptance cutoff to exercise the weak-match path reproducibly.
    # The companion acceptance tests above use the actual production cutoff.
    monkeypatch.setattr(recruiting, "MIN_SIMILARITY", 1.0)
    category, jd = REQUIREMENTS["MySQL"]
    proposal = SkillItem(skill_name="MySQL", category=category, original_context=jd)
    _, (result,) = evaluate_pinned_jd(snapshot, monkeypatch, jd, [proposal])
    witness, = result["evidence"]
    assert witness["technology_only"] and witness["similarity"] < 1
    assert result["score"] == 0 and not result["missing_mandatory"]
    _, _, sources, repo = snapshot
    path, code = witness["file_path"], witness["code_snippet"]
    assert_cited_span(path, witness["start_line"], witness["end_line"], code, sources)
    assert any(re.search(pattern, code) for pattern in ENTERPRISE_REFERENCES[repo]["MySQL"].get(path, ()))
