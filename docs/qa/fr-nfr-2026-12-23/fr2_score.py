"""FR2: score the saved extractions against the answer key. Usage: python fr2_score.py <extractions.json> <output.json>"""

import json
import re
import sys
from pathlib import Path

from client import RAW, save

ALIASES = {
    "reactjs": "react", "restful api": "rest api", "restful": "rest api", "rest": "rest api", "apache kafka": "kafka",
    "spring kafka": "kafka", "spring web": "spring mvc", "spring web mvc": "spring mvc", "hibernate": "jpa/hibernate", "jpa": "jpa/hibernate",
    "spring data jpa": "jpa/hibernate", "swagger": "swagger/openapi", "openapi": "swagger/openapi",
    "swagger ui": "swagger/openapi", "swagger / openapi 3": "swagger/openapi", "springdoc openapi": "swagger/openapi",
    "openapi/swagger": "swagger/openapi", "swagger / openapi": "swagger/openapi", "swagger/openapi 3": "swagger/openapi",
    "spring websocket": "websocket", "websocket api": "websocket", "socket.io-client": "socket.io", "eureka server": "eureka",
    "netflix eureka": "eureka", "spring cloud openfeign": "openfeign", "spring cloud gateway": "spring cloud",
    "express.js": "express", "node.js / express": "express", "nextauth.js": "nextauth", "nextauth.js (auth.js)": "nextauth", "material ui (mui)": "material ui",
    "mui": "material ui", "react query": "tanstack query", "tanstack react query": "tanstack query",
    "tanstack query (react query)": "tanstack query", "javamailsender": "spring mail", "spring boot starter mail": "spring mail",
    "smtp/javamailsender": "spring mail", "git/github": "git", "github": "git", "jakarta bean validation": "bean validation",
    "html5": "html", "css3": "css", "css3 / tailwind css": "tailwind css", "circuit breaker (resilience4j)": "resilience4j",
    "react router v6": "react router", "redis pub/sub": "redis", "docker compose": "docker", "spring data mongodb": "mongodb",
    "spring data redis": "redis", "spring security oauth2 client": "oauth2", "shadcn": "shadcn ui", "typescript": "typescript",
}
CATALOG = {"java", "javascript", "typescript", "python", "kotlin", "sql", "html", "thymeleaf", "jwt", "fastapi", "nestjs",
           "spring", "spring boot", "spring mvc", "spring security", "spring data", "jpa/hibernate", "mockmvc", "junit",
           "mockito", "react", "docker", "postgresql", "django", "flask", "pytest", "mysql", "redis", "node.js", "typeorm",
           "prisma", "rest api"}


def canonical(name):
    name = re.sub(r"\s+", " ", name.strip().casefold())
    name = ALIASES.get(name, name)
    bare = re.sub(r"\s*v?\d+(\.\d+)*(/\d+)*\+?$", "", name)
    return ALIASES.get(bare, bare)


def names(label):
    return {canonical(part) for part in label.split(" hoặc ")} if len(label) < 80 else set()


key = {jd: {canonical(name): level for level, group in levels.items() for name in group}
       for jd, levels in json.loads((Path(__file__).parent / "fr2_answer_key.json").read_text(encoding="utf-8")).items()
       if jd != "_rule"}
rows, totals = [], {}
for result in json.loads((RAW / sys.argv[1]).read_text(encoding="utf-8"))["results"]:
    answer, run = key[result["jd"]], result["run"]
    required = {name for name, level in answer.items() if level != "D"}
    accepted = {canonical(name): level[0] for name, level, _ in result.get("skills", [])}
    recognised = set(accepted).union(*(names(label) for label, _ in result.get("excluded", [])))
    in_scope = required & CATALOG
    shared = in_scope & set(accepted)
    row = {"run": run, "jd": result["jd"], "error": result.get("error"),
           "catalog_required": len(in_scope), "catalog_found": len(shared),
           "catalog_missed": sorted(in_scope - set(accepted)),
           "catalog_missed_but_listed_for_review": sorted((in_scope - set(accepted)) & recognised),
           "accepted": len(accepted), "accepted_not_in_jd_key": sorted(set(accepted) - set(answer)),
           "level_right": sum(accepted[name] == answer[name] for name in shared),
           "level_wrong": sorted(name for name in shared if accepted[name] != answer[name]),
           "all_required": len(required), "all_recognised": len(required & recognised),
           "all_missed": sorted(required - recognised)}
    rows.append(row)
    total = totals.setdefault(run, dict.fromkeys(("catalog_required", "catalog_found", "accepted", "wrong", "level_right",
                                                  "all_required", "all_recognised", "errors"), 0))
    for field in ("catalog_required", "catalog_found", "accepted", "level_right", "all_required", "all_recognised"):
        total[field] += row[field]
    total["wrong"] += len(row["accepted_not_in_jd_key"])
    total["errors"] += bool(row["error"])
for total in totals.values():
    total["catalog_recall"] = round(total["catalog_found"] / total["catalog_required"], 4)
    total["accepted_precision"] = round(1 - total["wrong"] / total["accepted"], 4)
    total["level_accuracy"] = round(total["level_right"] / total["catalog_found"], 4)
    total["all_explicit_recall"] = round(total["all_recognised"] / total["all_required"], 4)
save(sys.argv[2], {"totals": totals, "rows": rows})
print(json.dumps(totals, indent=1))
