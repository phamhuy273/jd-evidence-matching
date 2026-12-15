"""Choose citable demonstrations of the requested action within the eligible technology."""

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


def _source_link(url, sha, path, start, end):
    return dict(file_path=path, start_line=start, end_line=end,
                source_url=f"{url}/blob/{sha}/{quote(path)}#L{start}-L{end}")


def select_evidence(name, intent, candidates, sources, min_similarity, *, context="", direct_limit=5):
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
    ranked.sort(key=lambda pair: (-role_priority(intent, pair[1]), not pair[0].preferred_stack,
                                  bool(preferred_signal and preferred_signal not in pair[0].signals),
                                  -pair[0].similarity, str(pair[0].repo_id), pair[0].path,
                                  pair[0].start, pair[0].end))

    matches = [(row, role) for row, role in ranked if role_satisfies(intent, role)]
    # If the requested action is absent, at most one citation per supporting role
    # suffices to show the narrower result. A below-threshold result stays a single hint.
    direct_action = bool(strong and matches)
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
