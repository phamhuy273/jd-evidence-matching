"""FR5: ask the running app to explain skills, then check every citation against the file on GitHub.

Usage: python fr5_explain.py <output.json> <index report> <candidates per job>
"""

import json
import sys
import time

import requests

from client import RAW, api, clock, login, save, summary

output, index_report, per_job = sys.argv[1:]
jobs = json.loads((RAW / index_report).read_text(encoding="utf-8"))["jobs"]
http, files, samples, first_ms, cached_ms = login(), {}, [], [], []


def source(url):
    raw = url.split("#")[0].replace("https://github.com/", "https://raw.githubusercontent.com/").replace("/blob/", "/")
    if raw not in files:
        response = requests.get(raw, timeout=20)
        files[raw] = response.text.splitlines() if response.ok else None
    return files[raw]


for kind, job in jobs.items():
    ranking = sorted(api(http, "GET", f"enterprise/jobs/{job['id']}/results")["ranking"], key=lambda item: item["candidate_name"])
    for item in ranking[:int(per_job)]:
        for index, skill in enumerate(item["skills_assessment"]):
            if not skill["evidence"]:
                continue
            path = f"enterprise/evaluations/{item['id']}/skills/{index}/explanation"
            sample = {"job": kind, "candidate": item["candidate_name"], "skill": skill["skill_name"]}
            samples.append(sample)
            start = clock()
            try:
                answer = api(http, "POST", path)
            except RuntimeError as error:
                sample["error"] = str(error)
                continue
            first_ms.append(clock() - start)
            start = clock()
            again = api(http, "POST", path)
            cached_ms.append(clock() - start)
            sample.update(status=answer["status"], cached_second_time=again["cached"], claims=answer["claims"],
                          evidence=[{key: hit.get(key) for key in ("file_path", "start_line", "end_line", "code_snippet")}
                                    for hit in skill["evidence"]])
            for claim in answer["claims"]:
                claim["cited"] = bool(claim["citations"]) and all(
                    c["file_path"] and 1 <= c["start_line"] <= c["end_line"] for c in claim["citations"])
                lines = [source(c["source_url"]) for c in claim["citations"]]
                claim["lines_exist_on_github"] = all(
                    text is not None and c["end_line"] <= len(text) for c, text in zip(claim["citations"], lines))
            time.sleep(1.5)
    print(kind, len(samples), flush=True)
claims = [claim for sample in samples for claim in sample.get("claims", [])]
report = {"explanations": len(samples), "errors": sum("error" in sample for sample in samples),
          "review_required": sum(sample.get("status") == "REVIEW_REQUIRED" for sample in samples), "claims": len(claims),
          "claims_with_file_and_lines": sum(claim["cited"] for claim in claims),
          "claims_whose_lines_exist": sum(claim["lines_exist_on_github"] for claim in claims),
          "first_time": summary(first_ms), "cached": summary(cached_ms), "samples": samples}
save(output, report)
print({k: v for k, v in report.items() if k != "samples"})
