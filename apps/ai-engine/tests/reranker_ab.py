"""Capture live REST retrieval inputs, or compare ranking policies on those exact inputs."""

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter


GAP = 2.0
MAX_LENGTH = 384
THREADS = 4
REVISION = "90213ff"
MODEL = "onnx-community/bge-reranker-v2-m3-ONNX"


def capture(output):
    from engine.application.evidence.evidence_intent import role_satisfies
    from engine.application.workflows import recruiting
    from engine.application.workflows.indexing import enterprise_index_version, index_snapshot
    from engine.infrastructure import postgres
    from engine.infrastructure.github import fetch_repo_files
    from engine.infrastructure.ollama import check_embedding_fingerprint, embedding_fingerprint
    from .purpose_retrieval_cases import PurposeCase
    from .retrieval_baseline import FOCUSED, FOCUSED_REPO, evaluate_batch, inspect_case
    from .test_live_evidence_quality import PINS, assert_cited_span

    def rest(query, *witnesses):
        return PurposeCase("REST API", "API", query, "intent_match", witnesses)

    products = r"/ProductController\.java$"
    categories = r"/CategoryController\.java$"
    topics = r"/DeTaiController\.java$"
    suites = {
        FOCUSED_REPO: FOCUSED,
        "angel-raa/spring-security-jwt-authentication-and-authorization": (
            rest("Triển khai REST API để vô hiệu hóa sản phẩm.", (products, r"\bdisableOneById\(")),
            rest("Implement a REST API for paginated product listing.", (products, r"\bfindAll\(.*Pageable")),
            rest("Triển khai REST API để xóa danh mục sản phẩm.", (categories, r"\bdeleteCategory\(")),
            rest("Build REST APIs to create and delete product categories.",
                 (categories, r"\bsaveCategory\("), (categories, r"\bdeleteCategory\(")),
        ),
        "phamhuy273/thesishub": (
            rest("Triển khai REST API cho giảng viên duyệt đề tài.", (topics, r"\bgiangVienDuyet\(")),
            rest("Build a REST API to apply to join a thesis project.", (topics, r"\bungTuyenGhepDoi\(")),
            rest("Triển khai REST API cho giảng viên duyệt và từ chối đề tài.",
                 (topics, r"\bgiangVienDuyet\("), (topics, r"\bgiangVienTuChoi\(")),
        ),
    }
    fingerprint = embedding_fingerprint()
    if not fingerprint:
        raise RuntimeError("Need a verified BGE-M3 fingerprint")
    results = []
    for repo, cases in suites.items():
        sha = PINS[repo]
        owner, name = repo.split("/")
        sources = {f["file_path"]: f["content"].splitlines() for f in
                   fetch_repo_files(owner, name, sha, include_project_files=True)}
        with postgres.connect() as conn:
            try:
                with conn.cursor() as cur:
                    rid = index_snapshot(cur, owner, name, sha, f"https://github.com/{repo}",
                                         expected_fingerprint=fingerprint)
                    chunks = cur.execute("SELECT file_path,start_line,end_line,chunk_content,context_header "
                                         "FROM code_chunks WHERE repo_id=%s", (rid,)).fetchall()
                    headers = {(p, a, b, code): header for p, a, b, code, header in chunks}
                    indexed = [row[:4] for row in chunks]
                    for case in cases:
                        details, pools, timings = evaluate_batch((cur, rid, sources, repo), (case,))
                        rows = pools[case.name]
                        data = inspect_case(repo, case, details[case.name], rows, indexed, sources)
                        data["split"] = "pilot" if repo == FOCUSED_REPO else "new_repos"
                        data["baseline_ms"] = timings
                        for row, item in zip(rows, data["shortlist"], strict=True):
                            assert_cited_span(row.path, row.start, row.end, row.code, sources)
                            item["eligible"] = (row.similarity >= recruiting.MIN_SIMILARITY
                                                and role_satisfies(data["intent"], item["role"]))
                            item["code"] = row.code
                            item["passage"] = headers[(row.path, row.start, row.end, row.code)] + "\n" + row.code
                        results.append(data)
            finally:
                conn.rollback()
        print(f"{repo}: captured {len(cases)} queries", flush=True)
    check_embedding_fingerprint(fingerprint)
    output.write_text(json.dumps(dict(index_version=enterprise_index_version(fingerprint),
                                      cosine_cutoff=recruiting.MIN_SIMILARITY, cases=results),
                                 ensure_ascii=False, indent=1), encoding="utf-8")


def run_experiment(captured, model_dir, output):
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    start = perf_counter()
    graph = model_dir / "model_int8.onnx"
    options = ort.SessionOptions()
    options.intra_op_num_threads = THREADS
    session = ort.InferenceSession(str(graph), sess_options=options, providers=["CPUExecutionProvider"])
    tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=MAX_LENGTH, strategy="only_second")
    tokenizer.enable_padding(pad_id=tokenizer.token_to_id("<pad>"), pad_token="<pad>")
    input_names = [node.name for node in session.get_inputs()]
    model_load_ms = (perf_counter() - start) * 1000

    def score(pairs):
        scores = []
        for offset in range(0, len(pairs), 8):
            encoded = tokenizer.encode_batch(pairs[offset:offset + 8])
            inputs = {
                "input_ids": [e.ids for e in encoded],
                "attention_mask": [e.attention_mask for e in encoded],
                "token_type_ids": [e.type_ids for e in encoded],
            }
            logits, = session.run(None, {name: np.array(inputs[name], dtype=np.int64) for name in input_names})
            scores.extend(float(v) for v in logits.reshape(-1))
        if len(scores) != len(pairs) or not np.isfinite(scores).all():
            raise ValueError("Invalid reranker logits")
        return scores

    start = perf_counter()
    score([("REST API", "Returns current server status.")])
    warmup_ms = (perf_counter() - start) * 1000
    data = json.loads(captured.read_text(encoding="utf-8"))
    for case in data["cases"]:
        rows = [r for r in case["shortlist"] if r["eligible"]]
        if case["actual"] != "intent_match" or not rows:
            raise ValueError(f"Unsupported baseline evidence level: {case['query']}")
        query = f"{case['skill']} {case['category']} {case['query']}"
        pairs = [(query, row["passage"]) for row in rows]
        elapsed = []
        for _ in range(3):
            start = perf_counter()
            logits = score(pairs)
            for row, logit in zip(rows, logits, strict=True):
                row["reranker_logit"] = logit
            ranked = sorted(rows, key=lambda r: (-r["priority"], not r["preferred_stack"],
                                                 not r["preferred_signal"], -r["reranker_logit"], -r["cosine"]))
            unique = []
            seen = set()
            for row in ranked:
                if row["code"] not in seen:
                    seen.add(row["code"])
                    unique.append(row)
            rerank = unique[:len(case["hits"])]
            gated = [r for r in rerank if r["reranker_logit"] >= rerank[0]["reranker_logit"] - GAP]
            elapsed.append(round((perf_counter() - start) * 1000, 2))
        case["reranker_ms"] = elapsed
        case["scored_pairs"] = len(pairs)
        case["results"] = {"A": case.pop("hits"), "B_order": rerank, "B_filter": gated}
        for row in case["shortlist"]:
            del row["code"], row["passage"]
        print(f"{case['query']} | {len(pairs)} pairs | {elapsed}", flush=True)
    with graph.open("rb") as model_file:
        digest = hashlib.file_digest(model_file, "sha256").hexdigest()
    data.update(model=MODEL, revision=REVISION, model_sha256=digest, onnxruntime=ort.__version__,
                device="CPU", threads=THREADS, max_tokens=MAX_LENGTH, logit_gap=GAP,
                model_load_ms=round(model_load_ms, 2), warmup_ms=round(warmup_ms, 2))
    output.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["capture", "run"])
    parser.add_argument("captured", type=Path)
    parser.add_argument("--model-dir", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.mode == "capture":
        capture(args.captured)
    elif args.model_dir and args.output:
        run_experiment(args.captured, args.model_dir, args.output)
    else:
        parser.error("run requires --model-dir and --output")
