"""FR1: time from uploading a JD file until the saved record is read back.

Usage: python fr1_upload.py <output.json> <runs per file> <file> [<file> ...]
The first run after a restart is reported separately, because it carries warm-up cost.
"""

import sys
from pathlib import Path

from client import api, clock, login, save, summary

output, runs, *paths = sys.argv[1:]
http = login()
rows = []
for run in range(int(runs)):
    for path in map(Path, paths):
        # Each timed POST includes fetching its CSRF token, as api() does.
        start = clock()
        content = api(http, "POST", "jobs/document", files={"file": (path.name, path.read_bytes())})["content"]
        uploaded = clock()
        job = api(http, "POST", "jobs", {"title": f"FR1 {path.suffix} {run}", "content": content, "level": "FRESHER"})
        saved = clock()
        shown = api(http, "GET", "jobs/" + job["id"])
        end = clock()
        assert shown["content"].split() == content.split()
        rows.append({"file": path.name, "bytes": path.stat().st_size, "run": run, "words": len(content.split()),
                     "extract_ms": round(uploaded - start, 1), "save_ms": round(saved - uploaded, 1),
                     "read_ms": round(end - saved, 1), "total_ms": round(end - start, 1)})
report = {"first_request_ms": rows[0]["total_ms"], "rows": rows,
          "summary": {path.name: summary([row["total_ms"] for row in rows if row["file"] == path.name])
                      for path in map(Path, paths)},
          "over_2s": sum(row["total_ms"] > 2000 for row in rows)}
save(output, report)
print(report["first_request_ms"], report["summary"], "over 2 s:", report["over_2s"])
