"""FR2: run the product's skill extraction on every JD file. Run inside the AI container.

Usage: python fr2_extract.py <folder with jd_*.txt> <runs>   (JSON on stdout)
Starts one JD every 5 s: the first attempt, four at a time, ended with 12 of 50 calls failing.
"""

import json
import logging
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, "/app")
logging.disable(logging.CRITICAL)
from engine.infrastructure import gemini  # noqa: E402
from engine.infrastructure.gemini import configured_models, extract_skill_scope_from_jd  # noqa: E402

folder, runs = Path(sys.argv[1]), int(sys.argv[2])


local = threading.local()
send = gemini.requests.post


def recorded_post(*args, **kwargs):
    response = send(*args, **kwargs)
    local.statuses.append(response.status_code)
    return response


gemini.requests.post = recorded_post


def extract(job):
    index, (run, path) = job
    time.sleep(max(0, began + 5 * index - time.time()))
    local.statuses = []
    text = path.read_text(encoding="utf-8-sig")
    title = re.search(r"Vị trí:\s*(.+)", text).group(1).strip()
    start = time.perf_counter()
    try:
        data = extract_skill_scope_from_jd(title, text)
    except RuntimeError as error:
        return {"run": run, "jd": path.stem[3:], "error": str(error), "http": local.statuses}
    return {"run": run, "jd": path.stem[3:], "words": len(text.split()), "http": local.statuses, "seconds": round(time.perf_counter() - start, 3),
            "skills": [[s.skill_name, s.importance, s.alternative_group] for s in data.skills],
            "excluded": [[s.skill_name, s.reason] for s in data.excluded_skills],
            "warnings": [[w.skill_name, w.reason] for w in data.review_warnings]}


jobs = [(run, path) for run in range(1, runs + 1) for path in sorted(folder.glob("jd_*.txt"))]
began = time.time()
with ThreadPoolExecutor(3) as pool:
    results = list(pool.map(extract, enumerate(jobs)))
print(json.dumps({"measured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "models": configured_models(),
                  "results": results}, ensure_ascii=False, indent=1))
