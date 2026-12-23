"""NFR: matching time per candidate with 50 indexed repositories. Usage: python nfr_match.py <output.json> <index report> <evaluation worker container>"""

import json
import re
import subprocess
import sys
import time

from client import RAW, api, clock, login, save, summary

output, index_report, worker = sys.argv[1:]
jobs = json.loads((RAW / index_report).read_text(encoding="utf-8"))["jobs"]
http = login()
rows, results_ms = [], []
for kind, job in jobs.items():
    path = f"enterprise/jobs/{job['id']}/"
    for candidate in api(http, "GET", path + "candidates"):
        if candidate["repositories"][0]["status"] != "COMPLETED":
            rows.append({"job": kind, "candidate": candidate["name"], "status": "NOT_INDEXED"})
            continue
        start = clock()
        run = api(http, "POST", path + f"candidates/{candidate['id']}/evaluate", {"revision": job["revision"]})
        while True:
            state = next(item["run"] for item in api(http, "GET", path + "candidates") if item["id"] == candidate["id"])
            if state["status"] not in ("QUEUED", "RUNNING"):
                break
            time.sleep(0.02)
        rows.append({"job": kind, "candidate": candidate["name"], "run": state["id"], "status": state["status"],
                     "reused": run.get("reused"), "submit_to_result_ms": round(clock() - start, 1)})
    for _ in range(10):
        start = clock()
        ranking = api(http, "GET", path + "results")["ranking"]
        results_ms.append(clock() - start)
    print(kind, len(ranking), "ranked", flush=True)
time.sleep(1)
logs = subprocess.run(["docker", "logs", "--since", "10m", worker], capture_output=True, text=True, encoding="utf-8", errors="replace")
done = [row for row in rows if row["status"] == "SUCCEEDED"]
# One run at a time on one worker, so the log order is the submission order.
seconds = re.findall(r"Task enterprise\.run\[[0-9a-f-]+\] succeeded in ([0-9.]+)s", logs.stdout + logs.stderr)[-len(done):]
for row, value in zip(done, seconds, strict=True):
    row["run_ms"] = round(float(value) * 1000, 1)
report = {"repositories": len(done), "states": sorted({row["status"] for row in rows}),
          "run": summary([row["run_ms"] for row in done]),
          "submit_to_result": summary([row["submit_to_result_ms"] for row in done]),
          "over_3s": sum(row["submit_to_result_ms"] > 3000 for row in done), "results_page": summary(results_ms), "rows": rows}
save(output, report)
print({k: v for k, v in report.items() if k != "rows"})
