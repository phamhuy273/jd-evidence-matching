"""Inspect one indexed snapshot with the enterprise retriever, without creating an assessment."""

import argparse
import json
from urllib.parse import quote

from engine.application.evidence.evidence_scope import extensions_for_tags, match_basis, required_tags
from engine.application.workflows.indexing import enterprise_index_version
from engine.application.workflows.recruiting import skill_query
from engine.application.evidence.scoring import MIN_SIMILARITY, skill_score
from engine.infrastructure import postgres
from engine.infrastructure.github import canonical_repo
from engine.infrastructure.ollama import check_embedding_fingerprint, embed, embedding_fingerprint


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="Public GitHub repository URL")
    parser.add_argument("--sha", required=True, help="Full SHA of a previously indexed commit")
    parser.add_argument("--skill", required=True)
    parser.add_argument("--category", default="")
    parser.add_argument("--context", action="append", help="JD excerpt; repeat to compare excerpts")
    parser.add_argument("--depth", type=int, default=5, help="Inspect at least 5 ranks (including hits below threshold)")
    args = parser.parse_args()
    if args.depth < 5:
        parser.error("--depth must be at least 5 to reproduce the skill score")
    owner, repo = canonical_repo(args.repo)
    url = f"https://github.com/{owner}/{repo}"
    sha = args.sha.lower()
    contexts = args.context or [""]
    queries = [skill_query(args.skill, args.category, context) for context in contexts]

    fingerprint = embedding_fingerprint()
    if fingerprint is None:
        parser.exit(1, "Cannot verify the embedding model for this stored index.\n")
    with postgres.connect() as conn, conn.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")
        cur.execute("""SELECT id,indexed_file_count FROM repositories
                       WHERE repo_url=%s AND commit_hash=%s AND pipeline_version=%s
                         AND indexed_file_count IS NOT NULL LIMIT 1""", (url, sha, enterprise_index_version(fingerprint)))
        snapshot = cur.fetchone()
        if snapshot is None:
            parser.exit(1, "No completed enterprise index for this repo and SHA.\n")
        repo_id, file_count = snapshot
        runs = []
        for context, query, vector in zip(contexts, queries, embed(queries), strict=True):
            tags = required_tags(args.skill, args.category, context)
            # Show lower ranks and below-threshold hits so the user can see why a chunk was omitted.
            rows = postgres.nearest_source_chunks(cur, [repo_id], vector, float("-inf"), args.depth,
                                                  extensions=extensions_for_tags(tags), tags=tags)
            hits = []
            for rank, (_, path, start, end, kind, _, similarity) in enumerate(rows, 1):
                hits.append(dict(rank=rank, similarity=similarity, chunk_type=kind,
                                 selected=rank <= 5 and similarity >= MIN_SIMILARITY,
                                 source_url=f"{url}/blob/{sha}/{quote(path)}#L{start}-L{end}"))
            runs.append(dict(query=query, tags=tags, match_basis=match_basis(tags), skill_score=skill_score([hit for hit in hits if hit["selected"]]),
                             hits=hits))
    check_embedding_fingerprint(fingerprint)
    print(json.dumps(dict(repo=url, sha=sha, indexed_files=file_count, threshold=MIN_SIMILARITY,
                          runs=runs), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
