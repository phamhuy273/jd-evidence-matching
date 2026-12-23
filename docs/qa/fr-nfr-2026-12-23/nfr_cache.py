"""NFR1: index a commit that is already indexed. Usage: python nfr_cache.py <output.json> <listing.csv>

Submits one new candidate at a time, so no request waits behind another one.
Compare with the worker's own time: docker logs of the worker, "Task enterprise.index[id] succeeded in".
"""

import csv
import subprocess
import re
import sys
import time

from client import api, clock, login, save, summary

output, listing, *workers = sys.argv[1:]
http = login()
job = api(http, "POST", "jobs", {"title": "NFR1 cache " + output, "content": "Cần Java và Docker.", "level": "FRESHER",
                                "confirmDuplicate": True})
rows = []
with open(listing, encoding="utf-8-sig", newline="") as source:
    urls = [row["url"] for row in csv.DictReader(source)]
for number, url in enumerate(urls):
    start = clock()
    created = api(http, "POST", f"enterprise/jobs/{job['id']}/candidates",
                  {"name": f"C{number:02}", "repositories": [{"url": url}]})
    while True:
        state = next(item["repositories"][0] for item in api(http, "GET", f"enterprise/jobs/{job['id']}/candidates")
                     if item["id"] == created["id"])
        if state["status"] in ("COMPLETED", "FAILED"):
            break
        time.sleep(0.02)
    rows.append({"url": url, "task": created["task_ids"][0], "status": state["status"], "commit": state["commit_hash"],
                 "submit_to_ready_ms": round(clock() - start, 1)})
time.sleep(1)
logs = "".join(run.stdout + run.stderr for run in (subprocess.run(["docker", "logs", "--since", "10m", name],
               capture_output=True, text=True, encoding="utf-8", errors="replace") for name in workers))
seconds = dict(re.findall(r"Task enterprise\.index\[([0-9a-f-]+)\] succeeded in ([0-9.]+)s", logs))
for row in rows:
    if row["task"] in seconds:
        row["worker_ms"] = round(float(seconds[row["task"]]) * 1000, 1)
report = {"status": {state: sum(row["status"] == state for row in rows) for state in ("COMPLETED", "FAILED")},
          "submit_to_ready": summary([row["submit_to_ready_ms"] for row in rows]),
          "worker": summary([row["worker_ms"] for row in rows if "worker_ms" in row]),
          "worker_under_1s": sum(row.get("worker_ms", 1e9) < 1000 for row in rows),
          "submit_to_ready_under_1s": sum(row["submit_to_ready_ms"] < 1000 for row in rows), "rows": rows}
save(output, report)
print({k: v for k, v in report.items() if k != "rows"})
