"""Shared HTTP client for the FR/NFR measurements. Standard flow of a signed-in employer."""

import json
import os
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

BASE = os.environ.get("BENCH_WEB", "http://127.0.0.1:8095") + "/api/v1/"
RAW = Path(__file__).resolve().parent / "raw"


def login(email=None, password=None):
    http = requests.Session()
    api(http, "POST", "auth/login", {"email": email or os.environ["BENCH_EMAIL"],
                                       "password": password or os.environ["BENCH_PASSWORD"]})
    return http


def api(http, method, path, data=None, files=None):
    headers = {}
    if method != "GET":
        headers["X-CSRF-TOKEN"] = http.get(BASE + "auth/csrf", timeout=30).json()["data"]["token"]
    response = http.request(method, BASE + path, json=data, files=files, headers=headers, timeout=180)
    if not response.ok:
        raise RuntimeError(f"{method} {path} HTTP {response.status_code} {response.text[:300]}")
    return response.json()["data"]


def summary(ms):
    ordered = sorted(ms)
    p95 = ordered[max(0, -(-95 * len(ordered) // 100) - 1)]
    return {"n": len(ms), "min_ms": round(ordered[0], 1), "median_ms": round(statistics.median(ms), 1),
            "p95_ms": round(p95, 1), "max_ms": round(ordered[-1], 1)}


def save(name, report):
    RAW.mkdir(exist_ok=True)
    report = {"measured_at": datetime.now(timezone.utc).isoformat(), **report}
    (RAW / name).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


def clock():
    return time.perf_counter() * 1000
