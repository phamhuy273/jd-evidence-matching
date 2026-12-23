"""FR4: a React repository applies for the Java job. Also try a fork (FR3). Usage: python fr4_ranking.py <output.json> <java JD.txt> <java url> <react url> <fork url>

The job asks for Spring Boot (mandatory), React and Docker (preferred), so the React candidate can only score preferred items.
"""

import sys
import time

from client import api, login, save

output, jd, java_url, react_url, fork_url = sys.argv[1:]
http = login()
content = open(jd, encoding="utf-8-sig").read()
quote = "Có kinh nghiệm thực hành xây dựng RESTful API với Spring Boot"
react = next(line for line in content.splitlines() if "react" in line.casefold()).strip(" -*")
docker = "Biết đóng gói ứng dụng cơ bản bằng Docker / Docker Compose"
job = api(http, "POST", "jobs", {"title": "FR4 thiếu kỹ năng bắt buộc", "content": content, "level": "FRESHER", "confirmDuplicate": True})
skills = [("Spring Boot", "MANDATORY", quote), ("React", "PREFERRED", react), ("Docker", "PREFERRED", docker)]
approved = api(http, "PUT", f"jobs/{job['id']}/skills", {"revision": job["revision"], "skills": [
    {"skill_name": n, "category": "TECH", "importance": level, "original_context": q} for n, level, q in skills]})
path = f"enterprise/jobs/{job['id']}/"
ids = {name: api(http, "POST", path + "candidates", {"name": name, "repositories": [{"url": url}]})["id"]
       for name, url in (("Ung vien Java", java_url), ("Ung vien React", react_url), ("Repo fork", fork_url))}


def wait(check):
    for _ in range(240):
        rows = {row["id"]: row for row in api(http, "GET", path + "candidates")}
        if check(rows):
            return rows
        time.sleep(0.5)
    raise SystemExit("timed out")


rows = wait(lambda rows: all(row["repositories"][0]["status"] in ("COMPLETED", "FAILED") for row in rows.values()))
fork = rows[ids["Repo fork"]]["repositories"][0]
for name in ("Ung vien Java", "Ung vien React"):
    api(http, "POST", path + f"candidates/{ids[name]}/evaluate", {"revision": approved["revision"]})
wait(lambda rows: all(rows[ids[n]].get("run", {}).get("status") == "SUCCEEDED" for n in ("Ung vien Java", "Ung vien React")))
ranking = [{key: row.get(key) for key in ("candidate_name", "rank", "coverage_score", "ranking_score", "mandatory_missing")}
           | {"evidence": {s["skill_name"]: len(s["evidence"]) for s in row["skills_assessment"]}}
           for row in api(http, "GET", path + "results")["ranking"]]
save(output, {"job": job["id"], "skills": skills, "ranking": ranking, "fork": fork})
for row in ranking + [fork]:
    print(row)
