"""Eligibility of a source chunk for a named skill, independent of its cosine score."""

import re
import unicodedata


# Each key is a signal produced at index time. The first spelling is the name
# shown on a JD and used for scoring. Additional spellings are accepted aliases.
_TECHNOLOGIES = {
    "java": ("Java", "Core Java", "Java Core", "Java SE", "JDK"),
    "javascript": ("JavaScript", "JS", "ECMAScript"),
    "typescript": ("TypeScript", "TS"),
    "python": ("Python",), "kotlin": ("Kotlin",), "sql": ("SQL",), "html": ("HTML", "HTML5"),
    "thymeleaf": ("Thymeleaf",), "jwt": ("JWT", "JWTs", "JSON Web Token", "JSON Web Tokens"),
    "fastapi": ("FastAPI",), "nestjs": ("NestJS", "Nest.js", "Nest JS"),
    "spring": ("Spring", "Spring Framework"), "springboot": ("Spring Boot",),
    "springmvc": ("Spring MVC",), "springsecurity": ("Spring Security",), "springdata": ("Spring Data",),
    "jpa": ("JPA/Hibernate", "JPA", "Hibernate", "Spring Data JPA"), "mockmvc": ("MockMvc", "Spring MockMvc"),
    "junit": ("JUnit", "JUnit Jupiter"), "mockito": ("Mockito",), "react": ("React", "ReactJS", "React.js"),
    "docker": ("Docker", "Docker Compose", "docker-compose", "Dockerfile"),
    "postgresql": ("PostgreSQL", "Postgres"), "django": ("Django",), "flask": ("Flask",), "pytest": ("pytest",),
    "mysql": ("MySQL",), "redis": ("Redis",), "nodejs": ("Node.js", "NodeJS", "Node JS"),
    "typeorm": ("TypeORM",), "prisma": ("Prisma", "Prisma ORM"),
}
_CANONICAL = {alias.casefold().replace(" ", ""): key for key, names in _TECHNOLOGIES.items()
              for alias in (key, *names)}
_VERSION = re.compile(r"\s*(?:v(?:ersion)?\s*)?\d+(?:\.(?:\d+|x))*(?:/\d+)*\+?\s*$")
_REST_ALIASES = ("REST API", "REST APIs", "REST", "RESTful", "RESTful API", "RESTful APIs",
                 "HTTP REST API", "RESTful web services")
_REST_NAMES = {name.casefold().replace(" ", "") for name in _REST_ALIASES}
_SEMANTIC_CAPABILITIES = {"unittesting", "integrationtesting", "cicd", "continuousintegration",
                          "continuousdelivery", "messaging", "objectorientedprogramming", "oop"}
_LANGUAGE_SUFFIXES = {"java": (".java",), "javascript": (".js", ".jsx"), "typescript": (".ts", ".tsx"),
                      "python": (".py",), "kotlin": (".kt",), "sql": (".sql",), "html": (".html", ".htm")}
_JVM = (".java", ".kt", ".groovy", ".scala")
_SUFFIXES = {**_LANGUAGE_SUFFIXES,
             **dict.fromkeys(("spring", "springboot", "springmvc", "springsecurity", "springdata",
                              "jpa", "mockmvc", "junit", "mockito"), _JVM),
             **dict.fromkeys(("fastapi", "django", "flask", "pytest"), (".py",)),
             "spring": (*_JVM, ".properties", ".yml", ".yaml"), "springboot": (*_JVM, ".properties", ".yml", ".yaml"), "springboot_code": _JVM,
             "react": (".js", ".jsx", ".ts", ".tsx"), "nestjs": (".js", ".jsx", ".ts", ".tsx"),
             "typeorm": (".js", ".jsx", ".ts", ".tsx"), "prisma": (".js", ".jsx", ".ts", ".tsx", ".prisma"),
             "thymeleaf": (".html", ".htm")}


def _fold_context(context):
    words = unicodedata.normalize("NFKD", (context or "").casefold().replace("đ", "d"))
    return "".join(char for char in words if not unicodedata.combining(char))


def _rest_roles(context):
    words = _fold_context(context)
    api = r"(?:(?:http|restful|rest|web|public|external|third.party)\s+)*(?:apis?|endpoints?|routes?|services?)\b"
    server = re.search(r"\b(?:build|implement|design|expose|develop|provide|implementing|building|developing|"
                       r"xay dung|phat trien|thiet ke|trien khai|cung cap|tao)\s+(?:(?:an?|the|cac|mot|nhung)\s+)?" + api, words)
    client = re.search(r"\b(?:consume|call|integrate|consuming|calling|integrating|fetch from|"
                       r"tich hop|goi|tieu thu)\s+(?:(?:with|an?|the|cac|den|vao|mot)\s+)?" + api, words)
    if not server and not client:
        server = re.search(r"\b(?:server.side|phia may chu|phia backend)\b", words)
        client = re.search(r"\b(?:client.side|phia client|phia frontend)\b", words)
    if bool(server) == bool(client):
        return ("rest_server", "rest_client")
    return ("rest_server",) if server else ("rest_client",)


_JWT_ACTIONS = {
    "jwt_sign": r"sign(?:s|ing|ed)?|issu(?:e[sd]?|ing|ance)|mint(?:s|ing|ed)?|generat(?:e[sd]?|ing|ion)|ky|phat hanh|tao",
    "jwt_verify": r"verif(?:y|ies|ied|ying|ication)|validat(?:e[sd]?|ing|ion)|xac minh|xac thuc|kiem tra chu ky",
    "jwt_decode": r"decod(?:e[sd]?|ing)|giai ma",
    "jwt_config": r"configur(?:e[sd]?|ing|ation)|set up|cau hinh|thiet lap",
}
JWT_APPLICATION_TAGS = frozenset(_JWT_ACTIONS)
JWT_TEST_TAGS = {tag: tag.replace("jwt_", "jwt_test_", 1) for tag in _JWT_ACTIONS}
JWT_OPERATION_TAGS = JWT_APPLICATION_TAGS.union(JWT_TEST_TAGS.values())
_JWT_ACTION = r"(?!(?:issuance|generation|verification|validation|configuration)\b)(?:" + "|".join(_JWT_ACTIONS.values()) + ")"
_JWT_TARGET = r"(?:jwts?|json web tokens?|(?:(?:access|refresh|jwt)\s+)?tokens?)"
_JWT_VERBS = re.compile(
    rf"\b(?P<first>{_JWT_ACTION})\b(?:\s*(?:,|/|\band\b|\bor\b|\bva\b|\bhoac\b)\s*(?P<second>{_JWT_ACTION})\b)?"
    rf"\s+(?:(?:an?|the|cac|mot|nhung|of)\s+)?(?:signature\s+of\s+(?:the\s+)?)?{_JWT_TARGET}\b"
)
_JWT_NOUN = r"(?:signing|issuance|verification|validation|decoding|configuration)"
_JWT_NOUNS = re.compile(rf"\b{_JWT_TARGET}\s+(?:signature\s+)?({_JWT_NOUN})\b"
                        rf"(?:\s*(?:,|/|\band\b|\bor\b)\s*({_JWT_NOUN})\b)?")
_JWT_NOUN_OF = re.compile(rf"\b({_JWT_NOUN})\s+of\s+(?:(?:an?|the)\s+)?{_JWT_TARGET}\b")
_NEGATED_JWT_ACTION = re.compile(r"\b(?:not|never|without|khong(?:\s+(?:can|yeu cau|can phai|phai))?)\s*$")
_TEST_TERM = r"(?:tests?|testing|kiem thu)"
_JWT_TEST_PREFIX = re.compile(rf"\b{_TEST_TERM}\s+(?:(?:for|of|that|the|to|cover|covering|viec|cho|luong|chuc nang)\s+){{0,4}}$")
_JWT_TEST_SUFFIX = re.compile(rf"^\s+(?:(?:in|for|trong|unit|integration|end-to-end|e2e)\s+){{0,3}}{_TEST_TERM}\b")


def _jwt_roles(context):
    words = _fold_context(context)
    roles = set()
    for pattern in (_JWT_VERBS, _JWT_NOUNS, _JWT_NOUN_OF):
        for match in pattern.finditer(words):
            before = words[:match.start()]
            if _NEGATED_JWT_ACTION.search(before):
                continue
            test = _JWT_TEST_PREFIX.search(before) or _JWT_TEST_SUFFIX.search(words[match.end():])
            for tag, verb_pattern in _JWT_ACTIONS.items():
                if any(re.fullmatch(verb_pattern, verb) for verb in match.groups() if verb):
                    roles.add(JWT_TEST_TAGS[tag] if test else tag)
    return tuple(tag for operation in _JWT_ACTIONS for tag in (operation, JWT_TEST_TAGS[operation])
                 if tag in roles) or ("jwt",)


def required_tags(skill_name, category="", context=""):
    """None uses semantic source retrieval. An empty tuple means the named technology is unsupported."""
    name = skill_name.strip().casefold()
    compact = re.sub(r"[^a-z0-9]", "", name)
    if compact in _REST_NAMES:
        return _rest_roles(context)
    if compact in _SEMANTIC_CAPABILITIES:
        return None
    main, _, qualifier = name.partition("(")
    if qualifier and qualifier.endswith(")"):
        # A parenthetical language describes the framework. It cannot satisfy the framework on its own.
        main_tags = required_tags(main, category, context)
        inner_tags = required_tags(qualifier[:-1], category, context)
        if main_tags and inner_tags:
            return tuple(tag for tag in (*main_tags, *inner_tags) if tag not in _LANGUAGE_SUFFIXES) or main_tags
        if main_tags and re.fullmatch(r"(?:v?\d[\w.+/ -]*|lts)", qualifier[:-1].strip()):
            return main_tags
    name = _VERSION.sub("", name)
    tags = []
    for part in re.split(r"\s*(?:/|\||\(|\))\s*", name):
        if not part:
            continue
        key = "".join(_VERSION.sub("", part).split())
        if key not in _CANONICAL:
            return ()
        tags.append(_CANONICAL[key])
    if tags == ["jwt"]:
        return _jwt_roles(context)
    if tags == ["springboot"] and _explicit_boot_code(context):
        return ("springboot_code",)
    return tuple(dict.fromkeys(tags)) or None


def _explicit_boot_code(context):
    words = _fold_context(context)
    if re.search(r"\b(?:cau hinh|configur\w*|properties)\b", words):
        return False
    return bool(re.search(r"\b(?:khoi dong|xay dung|phat trien|lap trinh|bootstrap|bootstrapping|"
                          r"launch|start|implement|build|develop)(?:s|ed|ing)?\s+"
                          r"(?:(?:mot|cac|the|an?|new|spring boot|rest|backend)\s+){0,4}"
                          r"(?:ung dung|dich vu|apis?|endpoints?|applications?|services?)\b", words))


def eligible_extensions(skill_name):
    """Describe the file types of a named technology, when it has a single language family."""
    return extensions_for_tags(required_tags(skill_name))


def extensions_for_tags(tags):
    if not tags or any(tag not in _SUFFIXES for tag in tags):
        return None
    return tuple(dict.fromkeys(suffix for tag in tags for suffix in _SUFFIXES[tag]))


def match_basis(tags):
    if tags is None:
        return "semantic"
    return "direct" if tags else "unsupported"


def retrievable_skill_names():
    return sorted([names[0] for names in _TECHNOLOGIES.values()] + [_REST_ALIASES[0]], key=str.casefold)


def retrievable_skill_name(name):
    """Return one checkable technology, at the specificity its evidence can verify."""
    name = re.sub(r"\s*\(\s*(?:v?\d+(?:\.\d+)*\+?|lts)\s*\)\s*$", "", name.strip(), flags=re.I)
    if "(" in name or ")" in name:
        return None
    # Group aliases (Hibernate/JPA) and lower exact version requests to the base
    # technology. A conjunction or choice between different tools has no single detector.
    tags = required_tags(_VERSION.sub("", name.casefold()))
    if tags and set(tags) <= {"rest_server", "rest_client"}:
        return _REST_ALIASES[0]
    return _TECHNOLOGIES[tags[0]][0] if tags and len(tags) == 1 else None


def _mention_pattern(aliases):
    spellings = [r"\s*".join(re.escape(word) for word in alias.split())
                 for alias in sorted(aliases, key=len, reverse=True)]
    # Require word boundaries even for short aliases (SQL in MySQL, Java in JavaScript).
    # A version may immediately follow a technology name, such as JUnit5.
    return re.compile(r"(?<!\w)(?:" + "|".join(spellings) +
                      r")(?:v?\d+(?:\.\d+)*)?(?!\w)", re.I)


_MENTIONS = {names[0]: _mention_pattern(names) for names in _TECHNOLOGIES.values()}
_MENTIONS[_REST_ALIASES[0]] = _mention_pattern(_REST_ALIASES)
_PRODUCT_NAMES = _mention_pattern(("SQL Server",))


def technology_mentions(text):
    """Yield disjoint (start, end, canonical name) spans, longest product name first."""
    matches = [(match.start(), match.end(), name) for name, pattern in _MENTIONS.items()
               for match in pattern.finditer(text)]
    # Keep SQL Server as a distinct product without treating its "SQL" prefix as SQL.
    matches.extend((match.start(), match.end(), "") for match in _PRODUCT_NAMES.finditer(text))
    end = 0
    for start, stop, name in sorted(matches, key=lambda item: (item[0], -item[1])):
        if start >= end:
            end = stop
            if name:
                yield start, stop, name


def skill_mentioned_in_excerpt(canonical_name, excerpt):
    matches = list(_MENTIONS[canonical_name].finditer(excerpt))
    if not matches:
        return False
    # Award the most specific technology actually named. A standalone mention
    # elsewhere in this same sentence still supports the broader skill.
    longer_names = [match.span() for name, pattern in _MENTIONS.items() if name != canonical_name
                    for match in pattern.finditer(excerpt)]
    if canonical_name == "SQL":
        longer_names.extend(match.span() for match in _PRODUCT_NAMES.finditer(excerpt))
    return any(not any(lo <= match.start() and match.end() <= hi for lo, hi in longer_names)
               for match in matches)


def language_for_suffix(suffix):
    return next((name for name, suffixes in _LANGUAGE_SUFFIXES.items() if suffix in suffixes), None)


def technologies_for_signals(signals):
    names = {_TECHNOLOGIES[key][0] for key in signals if key in _TECHNOLOGIES}
    if "rest_server" in signals or "rest_client" in signals:
        names.add("REST API")
    return names
