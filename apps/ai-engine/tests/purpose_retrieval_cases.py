"""Hand-inspected source witnesses for the retrieval-purpose acceptance test."""

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class PurposeCase:
    name: str
    category: str
    excerpt: str
    expected_level: str
    # A citation must match both the path and the actual operation to count.
    witnesses: tuple[tuple[str, str], ...] = ()

    def matches(self, path, snippet):
        return any(re.search(p, path) and re.search(op, snippet, re.DOTALL) for p, op in self.witnesses)


APPLICATION = "Tham gia phát triển hệ thống backend cho ứng dụng thương mại điện tử sử dụng Java 17 và Spring Boot."
PERSISTENCE = "Quản lý cơ sở dữ liệu quan hệ, tối ưu hóa câu lệnh truy vấn với MySQL và Hibernate/JPA."
SECURITY = "Tích hợp bảo mật hệ thống sử dụng Spring Security và JWT (JSON Web Token)."
REST = "Xây dựng các RESTful API phục vụ cho ứng dụng Web và Mobile."
WORKFLOWS = (
    (r"/JobService\.java$", r"jobDescriptionRepository\.save\(.*aiEngineClient\.extractSkills\(.*getRequiredSkills\(\)\.addAll"),
    (r"/MatchingService\.java$", r"findByRepoUrlAndCommitHash\(.*aiEngineClient\.evaluateAsync\("),
)
# These are the actual approved excerpts/categories of the audited v9 JD. A workflow
# proves backend implementation, not the e-commerce domain or Java 17 proficiency.
AUDITED = "phamhuy273/jd-evidence-matching"
AUDITED_CASES = (
    PurposeCase("Java", "Backend", APPLICATION, "intent_match", WORKFLOWS),
    PurposeCase("Spring Boot", "Backend", APPLICATION, "intent_match", WORKFLOWS),
    PurposeCase("REST API", "Backend", REST, "intent_match", (
        (r"/(?:Matching|Job)Controller\.java$", r"@(?:Get|Post)Mapping\(.*return ResponseEntity\."),
        (r"apps/ai-engine/routers/matching\.py$", r"@router\.(?:get|post)\(.*return StandardResponse\("),
    )),
    # Five ORM definitions in the old result confirmed JPA; none established query tuning.
    PurposeCase("JPA/Hibernate", "Backend", PERSISTENCE, "technology_only"),
    PurposeCase("JWT", "Backend", SECURITY, "none"),
    PurposeCase("MySQL", "Database", PERSISTENCE, "none"),
    PurposeCase("Spring Security", "Backend", SECURITY, "none"),
)


OTHER_CASES = (
    ("angel-raa/spring-security-jwt-authentication-and-authorization", PurposeCase(
        "Spring Boot", "FRAMEWORK", "Develop backend services with Spring Boot.", "intent_match", (
            (r"/(?:Category|Product)ServiceImplementation\.java$", r"(?:findById\(.*orElseThrow|findAll\(.*\.map\(|repository\.save\()"),
            (r"/UserServiceImpl\.java$", r"bCryptPasswordEncoder\.encode\(.*userRepository\.save\("),
            (r"/AuthenticationServiceImpl\.java$", r"(?:userService\.\w+\(.*generateToken\(|authenticationManager\.authenticate\(|"
             r"jwtTokenService\.extract(?:Expiration|JwtFromRequest)\(.*tokenRepository\.save\()"),
            (r"/(?:Product|Category)Controller\.java$", r"@(?:Get|Put|Post|Patch|Delete)Mapping\b.*return ResponseEntity\."),
        ))),
    ("spring-guides/gs-messaging-redis", PurposeCase(
        "Redis", "DATABASE", "Publish messages to Redis from the backend.", "intent_match",
        ((r"/MessagingRedisApplication\.java$", r"template\.convertAndSend\("),))),
    ("typeorm/typescript-example", PurposeCase(
        "TypeORM", "FRAMEWORK", "Map database entities with TypeORM.", "intent_match",
        ((r"^src/entity/(Post|Category)\.ts$", r"@Entity\(.*@Column\("),))),
    ("notiz-dev/nestjs-prisma-starter", PurposeCase(
        "Prisma", "FRAMEWORK", "Define data models with Prisma.", "intent_match",
        ((r"^prisma/schema\.prisma$", r"model (?:User|Post) \{"),))),
    ("notiz-dev/nestjs-prisma-starter", PurposeCase(
        "Prisma", "FRAMEWORK", "Implement user updates with Prisma.", "intent_match",
        ((r"^src/users/users\.service\.ts$", r"this\.prisma\.user\.update\("),))),
    ("notiz-dev/nestjs-prisma-starter", PurposeCase(
        "Node.js", "RUNTIME", "Run the production application with Node.js.", "intent_match",
        ((r"^package\.json$", r'"start:prod"\s*:\s*"node dist/main"'),))),
    ("notiz-dev/nestjs-prisma-starter", PurposeCase(
        "Node.js", "RUNTIME", "Implement an HTTP server in Node.js.", "technology_only")),
    ("spring-guides/gs-accessing-data-mysql", PurposeCase(
        "MySQL", "DATABASE", "Optimize MySQL query performance.", "technology_only")),
    ("spring-guides/gs-securing-web", PurposeCase(
        "Spring Security", "FRAMEWORK", "Configure Spring Security access rules with SecurityFilterChain.",
        "intent_match", ((r"/WebSecurityConfig\.java$", r"SecurityFilterChain.*authorizeHttpRequests\("),))),
    ("spring-guides/gs-securing-web", PurposeCase(
        "MockMvc", "TESTING", "Write MockMvc tests for HTTP authentication and protected resources.", "intent_match",
        ((r"/SecuringWebApplicationTests\.java$", r"mockMvc\.perform\(.*(?:andExpect\((?:un)?authenticated\(|"
          r'redirectedUrl\("/login"\)|contains\("Hello user!"\))'),))),
    ("spring-guides/gs-securing-web", PurposeCase(
        "JUnit", "TESTING", "Write JUnit tests that verify authentication.", "intent_match",
        ((r"/SecuringWebApplicationTests\.java$", r"@Test\b.*mockMvc\.perform\(.*(?:andExpect\((?:un)?authenticated\(|"
          r'redirectedUrl\("/login"\)|contains\("Hello user!"\))'),))),
    ("spring-guides/gs-securing-web", PurposeCase(
        "HTML", "LANGUAGE", "Build a login form using HTML.", "intent_match",
        ((r"/resources/templates/login\.html$",
          r'<form[^>]*method="post".*name="username".*type="password".*type="submit"'),))),
    ("phamhuy273/se347-smart-travel-planner", PurposeCase(
        "NestJS", "FRAMEWORK", "Build REST endpoints with NestJS.", "intent_match",
        ((r"^backend/src/.*\.controller\.ts$",
          r"@(?:Get|Post|Patch|Put|Delete)\(.*\)\s*(?::[^{]+)?\s*\{.*(?:return |this\.)"),))),
    ("phamhuy273/se347-smart-travel-planner", PurposeCase(
        "JWT", "SECURITY", "Phát hành token JWT cho người dùng khi đăng nhập.", "intent_match",
        ((r"^backend/src/modules/auth/auth\.service\.ts$", r"this\.jwtService\.signAsync\("),))),
    ("phamhuy273/se347-smart-travel-planner", PurposeCase(
        "JWT", "SECURITY", "Sign JWTs for integration tests.", "intent_match",
        ((r"^backend/test/.*\.ts$", r"\bjwt\.sign\("),))),
    ("phamhuy273/thesishub", PurposeCase(
        "Spring Boot", "FRAMEWORK", "Khởi động ứng dụng Spring Boot.", "intent_match",
        ((r"/ThesishubApplication\.java$", r"SpringApplication\.run\(|@SpringBootApplication\b"),))),
    ("phamhuy273/traceboard", PurposeCase(
        "Spring Boot", "FRAMEWORK", "Xây dựng ứng dụng backend bằng Spring Boot.", "none")),
    ("phamhuy273/traceboard", PurposeCase(
        "PostgreSQL", "DATABASE", "Implement idempotent inserts in PostgreSQL using ON CONFLICT.", "intent_match",
        ((r"^backend/app/api/v1/review_history\.py$", r"db\.scalar\(insert\(Turn\).*\.on_conflict_do_nothing\("),))),
    ("phamhuy273/traceboard", PurposeCase(
        "PostgreSQL", "DATABASE", "Map PostgreSQL table columns to JSONB.", "intent_match", (
            (r"^backend/app/db/models\.py$", r"mapped_column\(\s*(?:postgresql\.)?JSONB\b"),
            (r"^backend/alembic/versions/.+\.py$", r"sa\.Column\(\s*['\"][\w]+['\"]\s*,\s*(?:postgresql\.)?JSONB\b"),
        ))),
)
