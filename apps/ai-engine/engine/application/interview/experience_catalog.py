"""Versioned, anonymous prompts. Runtime never reads prompt text from PostgreSQL."""
import hashlib
import json
from pathlib import Path
import re


def identity(row):
    fields = ("repo", "sha", "path", "start", "end", "digest", "tag", "stack", "operation", "question")
    key = json.dumps([row[k] for k in fields], ensure_ascii=False)
    return "public_" + hashlib.sha256(key.encode()).hexdigest()[:24]


def anonymous(question):
    return (bool(re.fullmatch(r"[^\W\d_][^\W\d_ ,]*(?:,? [^\W\d_]+){6,34}\?", question))
            and question[1:] == question[1:].lower())


def load_catalog():
    path = Path(__file__).with_name("experience_cases.json")
    rows = json.loads(path.read_text(encoding="utf-8"))
    entries = {}
    questions, sources = set(), set()
    for row in rows:
        question = row["question"]
        source = (row["repo"], row["sha"], row["path"], row["start"])
        if (not anonymous(question) or question in questions or source in sources
                or row["operation"] in ("general", "unknown")
                or row["tag"] not in ("java", "spring boot", "nestjs")
                or not re.fullmatch(r"[\w.-]+/[\w.-]+", row["repo"])
                or not re.fullmatch(r"[a-f0-9]{40}", row["sha"])
                or not re.fullmatch(r"[\w./-]+\.(java|ts)", row["path"])
                or ".." in row["path"]):
            raise ValueError("Invalid public experience")
        entries[identity(row)] = row
        questions.add(question)
        sources.add(source)
    return entries


CATALOG = load_catalog()
