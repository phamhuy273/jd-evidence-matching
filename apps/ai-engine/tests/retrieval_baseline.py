"""Run with python -m tests.retrieval_baseline OUTPUT_DIR against live pgvector/Ollama."""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from time import perf_counter
from urllib.parse import quote

import pytest

from engine.application.evidence.evidence_intent import evidence_role, role_priority
from engine.application.evidence.evidence_scope import technology_mentions
from engine.application.workflows import recruiting
from engine.application.workflows.indexing import enterprise_index_version, index_snapshot
from engine.contracts import SkillItem
from engine.infrastructure import postgres
from engine.infrastructure.github import fetch_repo_files
from engine.infrastructure.ollama import check_embedding_fingerprint, embedding_fingerprint
from .purpose_retrieval_cases import AUDITED, AUDITED_CASES, OTHER_CASES, PurposeCase
from .test_live_evidence_quality import PINS, assert_cited_span, evaluate_pinned_jd


# Assign whole repositories before running. Existing regression cases are known to the project.
HOLDOUT = {"notiz-dev/nestjs-prisma-starter", "spring-guides/gs-securing-web",
           "phamhuy273/traceboard"}
SUPPORT = {
    (AUDITED, "JPA/Hibernate"): ((r"\.java$", r"extends\s+JpaRepository|@Entity\b"),),
    ("spring-guides/gs-accessing-data-mysql", "MySQL"): (
        (r"application\.properties$", r"jdbc:mysql:"), (r"compose\.yaml$", r"image:.*mysql:")),
    ("notiz-dev/nestjs-prisma-starter", "Node.js"): ((r"^package\.json$", r"node dist/main"),),
}
FOCUSED_REPO = "phamhuy273/se347-smart-travel-planner"
TRIPS_CONTROLLER = r"^backend/src/modules/trips/trips\.controller\.ts$"
FOCUSED = (
    PurposeCase("REST API", "API", "Triển khai REST API để xóa chuyến đi.", "intent_match",
                ((TRIPS_CONTROLLER, r"@Delete\(':id'\)"),)),
    PurposeCase("REST API", "API", "Implement a REST API endpoint for trip statistics.", "intent_match",
                ((TRIPS_CONTROLLER, r"@Get\('statistics'\)"),)),
    PurposeCase("REST API", "API", "Triển khai REST API để thêm ngày vào chuyến đi.", "intent_match",
                ((TRIPS_CONTROLLER, r"@Post\(':id/days'\)"),)),
    PurposeCase("REST API", "API", "Implement a REST API endpoint that refreshes authentication tokens.",
                "intent_match", ((r"^backend/src/modules/auth/auth\.controller\.ts$",
                                  r"@Post\('refresh-token'\)"),)),
)


def batches():
    groups = defaultdict(list)
    groups[AUDITED].append(AUDITED_CASES)
    for repo, case in OTHER_CASES:
        groups[repo].append((case,))
    groups[FOCUSED_REPO].append((PurposeCase(
        "Java", "LANGUAGE", "Xây dựng dịch vụ backend bằng Java.", "none"),))
    return groups


def evaluate_batch(snapshot, cases):
    pools = {}
    times = []
    retrieve = postgres.ranked_source_candidates
    evaluate = recruiting.evaluate

    def capture(*args, **kwargs):
        rows = retrieve(*args, **kwargs)
        pools[kwargs["skill"]] = rows
        return rows

    def timed(*args):
        start = perf_counter()
        evaluate(*args)
        times.append(round((perf_counter() - start) * 1000, 2))

    jd = "\n".join(dict.fromkeys(c.excerpt for c in cases))
    skills = [SkillItem(skill_name=c.name, category=c.category, original_context=c.excerpt) for c in cases]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(postgres, "ranked_source_candidates", capture)
        patch.setattr(recruiting, "evaluate", timed)
        for _ in range(3):
            _, details = evaluate_pinned_jd(snapshot, patch, jd, skills)
    return {d["skill_name"]: d for d in details}, pools, times


def inspect_case(repo, case, result, rows, indexed, sources):
    refs = case.witnesses or SUPPORT.get((repo, case.name), ())

    def is_reference(path, code):
        return any(re.search(p, path) and re.search(op, code, re.S) for p, op in refs)

    references = []
    for path, start, end, code in indexed:
        if is_reference(path, code):
            assert_cited_span(path, start, end, code, sources)
            references.append([path, start, end])
    shortlist = []
    intent = result["query_intent"]
    signal = None
    if case.name in ("Java", "Spring Boot") and intent == "implementation":
        has_rest = any(name == "REST API" for _, _, name in technology_mentions(case.excerpt))
        signal = "impl_http_handler" if has_rest else "impl_java_workflow"
    for row in rows:
        role = "implementation" if row.anchor else evidence_role(
            case.name, row.path, row.kind, row.code, row.signals, intent=intent)
        shortlist.append(dict(path=row.path, first=row.start, last=row.end,
                              cosine=row.similarity, role=role, priority=role_priority(intent, role),
                              preferred_stack=row.preferred_stack,
                              preferred_signal=bool(signal and signal in row.signals),
                              reference=is_reference(row.path, row.code)))
    hits = []
    for hit in result["evidence"]:
        p, a, b = hit["file_path"], hit["start_line"], hit["end_line"]
        assert_cited_span(p, a, b, hit["code_snippet"], sources)
        assert hit["source_url"] == f"https://github.com/{repo}/blob/{PINS[repo]}/{quote(p)}#L{a}-L{b}"
        hits.append(dict(path=p, first=a, last=b, role=hit["evidence_role"], cosine=hit["similarity"],
                         reference=is_reference(p, hit["code_snippet"]), url=hit["source_url"]))
    ranks = [i for i, hit in enumerate(hits, 1) if hit["reference"]]
    return dict(repo=repo, sha=PINS[repo], split="holdout" if repo in HOLDOUT else "dev",
                skill=case.name, category=case.category, query=case.excerpt, expected=case.expected_level,
                actual=result["evidence_level"], intent=intent, witness_patterns=refs,
                indexed_references=references, shortlist=shortlist, hits=hits,
                first_reference_rank=ranks[0] if ranks else None)


def main(out, focused=False):
    out.mkdir(parents=True, exist_ok=True)
    fingerprint = embedding_fingerprint()
    assert fingerprint, "A verified Ollama digest is required for the baseline"
    results, timings = [], []
    suite = {FOCUSED_REPO: [(case,) for case in FOCUSED]} if focused else batches()
    for repo, groups in suite.items():
        sha = PINS[repo]
        owner, name = repo.split("/")
        sources = {f["file_path"]: f["content"].splitlines() for f in
                   fetch_repo_files(owner, name, sha, include_project_files=True)}
        with postgres.connect() as conn:
            try:
                with conn.cursor() as cur:
                    rid = index_snapshot(cur, owner, name, sha, "https://github.com/" + repo,
                                         expected_fingerprint=fingerprint)
                    indexed = cur.execute("SELECT file_path,start_line,end_line,chunk_content FROM code_chunks "
                                          "WHERE repo_id=%s ORDER BY file_path,start_line,end_line", (rid,)).fetchall()
                    for cases in groups:
                        details, pools, elapsed = evaluate_batch((cur, rid, sources, repo), cases)
                        timings.append(dict(repo=repo, queries=[c.excerpt for c in cases], evaluate_ms=elapsed))
                        for c in cases:
                            result = inspect_case(repo, c, details[c.name], pools[c.name], indexed, sources)
                            if focused:
                                result["split"] = "focused"
                            results.append(result)
            finally:
                conn.rollback()
        print(f"{repo}: {len(results)} cases completed", flush=True)
        check_embedding_fingerprint(fingerprint)
        report = dict(index_version=enterprise_index_version(fingerprint), cutoff=recruiting.MIN_SIMILARITY,
                      timings=timings, cases=results)
        filename = "focused.json" if focused else "baseline.json"
        (out / filename).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--focused", action="store_true", help="Run the four narrow REST requirements.")
    args = parser.parse_args()
    main(args.output_dir, args.focused)
