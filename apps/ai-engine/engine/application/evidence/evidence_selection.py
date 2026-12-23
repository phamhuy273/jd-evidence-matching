"""Choose citable demonstrations of the requested action within the eligible technology."""

import re
from urllib.parse import quote

from engine.application.evidence.evidence_intent import evidence_role, role_priority, role_satisfies
from engine.application.evidence.evidence_scope import technology_mentions
from engine.application.evidence.source_kind import source_kind


_STACK = {
    "Java": "jvm", "Kotlin": "jvm", "Spring": "jvm", "Spring Boot": "jvm", "Spring MVC": "jvm",
    "TypeScript": "node", "JavaScript": "node", "NestJS": "node", "Node.js": "node",
    "Python": "python", "FastAPI": "python", "Django": "python", "Flask": "python",
}
_EXTENSIONS = {"jvm": (".java", ".kt"), "node": (".ts", ".js", ".tsx", ".jsx"), "python": (".py",)}


def preferred_stack(skill, skills):
    if skill.name != "REST API":
        return ()
    named = [name for _, _, name in technology_mentions(skill.context or "") if name in _STACK]
    # A clause naming two stacks or a JD offering alternative stacks has no single preference.
    if not named and any(s.alternative_group and s.name in _STACK for s in skills):
        return ()
    names = named or [s.name for s in skills if s.priority == "MANDATORY" and s.name in _STACK]
    stacks = {_STACK[name] for name in names}
    return _EXTENSIONS[stacks.pop()] if len(stacks) == 1 else ()


_LANGUAGES = {"Java", "Kotlin", "JavaScript", "TypeScript", "Python"}
_TOOL_FILE = re.compile(r"\.d\.ts$|(?:^|/)(?:[\w.-]+\.config|\.[\w-]+rc)\.[cm]?[jt]sx?$", re.I)
_TEST_FILE = re.compile(r"(?:^|/)(?:tests?|__tests__)/|[._-](?:test|spec)\.\w+$|(?:^|/)src/test/", re.I)
_LOGIC = re.compile(r"=>|\b(?:if|for|while|switch|try|return|await|yield)\b")
# Keep a slightly less similar snippet when the closest one was already shown for another skill.
_REPEAT_PENALTY = 0.05


def _lines(code):
    return sum(bool(line.strip()) for line in code.splitlines())


def _thin(row):
    """A line or two, or a tool's own settings file, gives a reader little to judge."""
    return bool(_TOOL_FILE.search(row.path)) or _lines(row.code) <= 2


def _substantive(row):
    return not _thin(row) and not _TEST_FILE.search(row.path) and _lines(row.code) >= 4 and bool(_LOGIC.search(row.code))


def _diverse(ranked, tier, used):
    """Order by tier, then by similarity after discounting repeated snippets and files."""
    left, ordered, files = list(ranked), [], {}
    while left:
        def key(pair):
            row = pair[0]
            repeats = files.get((row.repo_id, row.path), 0) + ((str(row.repo_id), row.path, row.start) in used)
            return (*tier(pair), -(row.similarity - _REPEAT_PENALTY * repeats),
                    str(row.repo_id), row.path, row.start, row.end)
        best = min(left, key=key)
        left.remove(best)
        ordered.append(best)
        file_key = (best[0].repo_id, best[0].path)
        files[file_key] = files.get(file_key, 0) + 1
    return ordered


def _source_link(url, sha, path, start, end):
    return dict(file_path=path, start_line=start, end_line=end,
                source_url=f"{url}/blob/{sha}/{quote(path)}#L{start}-L{end}")


def select_evidence(name, intent, candidates, sources, min_similarity, *, context="", direct_limit=5, used=()):
    strong = [row for row in candidates if row.similarity >= min_similarity]
    ranked = []
    for row in strong or candidates:
        role = "implementation" if row.anchor else evidence_role(
            name, row.path, row.kind, row.code, row.signals, intent=intent)
        ranked.append((row, role))
    preferred_signal = None
    if name in ("Java", "Spring Boot") and intent == "implementation":
        explicit_http = any(tech == "REST API" for _, _, tech in technology_mentions(context or ""))
        preferred_signal = "impl_http_handler" if explicit_http else "impl_java_workflow"
    language = intent == "technology" and name in _LANGUAGES

    def tier(pair):
        row, role = pair
        return (-role_priority(intent, role), not row.preferred_stack,
                bool(preferred_signal and preferred_signal not in row.signals),
                name == "Spring Security" and role != "auth_configuration", language and not _substantive(row), _thin(row))

    ranked.sort(key=tier)
    ranked = _diverse(ranked[:80], tier, used)

    matches = [(row, role) for row, role in ranked if role_satisfies(intent, role)]
    # If the requested action is absent, at most one citation per supporting role
    # suffices to show the narrower result. A below-threshold result stays a single hint.
    direct_action = bool(strong and matches)
    if direct_action and language:
        # A generated starter file mentions the language without showing how it is used.
        direct_action = any(_substantive(row) for row, _ in matches)
    if intent == "api_contracts" and direct_action:
        # Preserve both directions in the limited citations even if many responses rank first.
        covered = set()
        representatives = []
        for pair in matches:
            sides = {"request_contract", "response_contract"} if pair[1] == "api_contracts" else {pair[1]}
            if sides - covered:
                representatives.append(pair)
                covered.update(sides)
            if len(covered) == 2:
                break
        direct_action = len(covered) == 2
        matches = representatives + [pair for pair in matches if pair not in representatives]
    pool = matches if direct_action else ranked
    hits, roles, seen = [], set(), set()
    for row, role in pool:
        if row.code in seen or (not direct_action and role in roles):
            continue
        url, sha = sources[row.repo_id]
        hit = _source_link(url, sha, row.path, row.start, row.end)
        hit.update(chunk_type=row.kind, code_snippet=row.code, similarity=row.similarity,
                   source_kind=source_kind(row.path, row.kind), evidence_role=role, technology_only=not strong)
        if row.anchor:
            hit["framework_anchor"] = _source_link(url, sha, *row.anchor)
        hits.append(hit)
        roles.add(role)
        seen.add(row.code)
        if not strong or len(hits) >= (direct_limit if direct_action else 2):
            break
    level = "intent_match" if direct_action else "technology_only" if hits else "none"
    return hits, level
