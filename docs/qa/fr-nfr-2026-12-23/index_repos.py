"""FR3: submit the group's 50 listed repositories through the web API and wait for the index.

Usage: python index_repos.py <output.json> <data folder D02> <java JD.txt> <react JD.txt>
Java repositories join the Java job, React/TS repositories join the React job, one candidate each.
"""

import csv
import sys
import time
from pathlib import Path

from client import api, clock, login, save, summary

output, data, java_jd, react_jd = sys.argv[1:]
SKILLS = {
    "java": [("Java", "MANDATORY", "Nắm vững nền tảng lập trình hướng đối tượng (OOP), cấu trúc dữ liệu giải thuật và ngôn ngữ Java"),
             ("Spring Boot", "MANDATORY", "Có kinh nghiệm thực hành xây dựng RESTful API với Spring Boot"),
             ("REST API", "MANDATORY", "Có kinh nghiệm thực hành xây dựng RESTful API với Spring Boot"),
             ("Spring Security", "MANDATORY", "Hiểu và đã từng cài đặt xác thực/phân quyền bằng Spring Security và JWT."),
             ("JWT", "MANDATORY", "Hiểu và đã từng cài đặt xác thực/phân quyền bằng Spring Security và JWT."),
             ("Docker", "PREFERRED", "Biết đóng gói ứng dụng cơ bản bằng Docker / Docker Compose"),
             ("Redis", "PREFERRED", "Có hiểu biết hoặc từng tích hợp hàng đợi thông điệp RabbitMQ hoặc bộ nhớ đệm Redis.")],
    "react": [("React", "MANDATORY", "Có kinh nghiệm thực tế phát triển ứng dụng SPA với ReactJS"),
              ("TypeScript", "MANDATORY", "TypeScript (Interfaces, Generics, Type Safety)"),
              ("HTML", "MANDATORY", "Thành thạo xây dựng giao diện bằng HTML5, CSS3 và Tailwind CSS"),
              ("REST API", "MANDATORY", "Biết cách tích hợp RESTful API")],
}
http = login()
report = {"jobs": {}, "intake_ms": [], "repositories": []}
for kind, jd, listing in (("java", java_jd, "java_repos_cleaned.csv"), ("react", react_jd, "react_ts_repos_cleaned.csv")):
    content = Path(jd).read_text(encoding="utf-8-sig")
    job = api(http, "POST", "jobs", {"title": "NFR 50 kho " + kind, "content": content, "level": "FRESHER", "confirmDuplicate": True})
    skills = [{"skill_name": name, "category": "TECH", "importance": level, "original_context": quote}
              for name, level, quote in SKILLS[kind]]
    approved = api(http, "PUT", f"jobs/{job['id']}/skills", {"revision": job["revision"], "skills": skills})
    report["jobs"][kind] = {"id": job["id"], "revision": approved["revision"], "status": approved["status"]}
    with open(Path(data) / listing, encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            start = clock()
            api(http, "POST", f"enterprise/jobs/{job['id']}/candidates",
                {"name": row["repo_id"], "repositories": [{"url": row["url"]}]})
            report["intake_ms"].append(round(clock() - start, 1))
report["intake_summary"] = summary(report["intake_ms"])
print("intake", report["intake_summary"], flush=True)

began = time.time()
while True:
    candidates = [item for job in report["jobs"].values()
                  for item in api(http, "GET", f"enterprise/jobs/{job['id']}/candidates")]
    states = [item["repositories"][0]["status"] for item in candidates]
    done = sum(state in ("COMPLETED", "FAILED") for state in states)
    print(round(time.time() - began), done, "of", len(states), "failed", states.count("FAILED"), flush=True)
    if done == len(states) or time.time() - began > 3000:
        break
    time.sleep(20)
report["index_seconds"] = round(time.time() - began)
report["repositories"] = [{"candidate": item["name"], **item["repositories"][0]} for item in candidates]
save(output, report)
