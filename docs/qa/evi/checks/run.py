"""Offline QA of the model/evaluator boundary. Public code only, no user sessions."""
import csv
import json
import os
import time
from pathlib import Path
from types import SimpleNamespace
import psycopg
from engine.application.interview import agent, criteria, assessment
from engine.infrastructure.gemini_agent import generate_agent_json, FINISH_ONLY_SCHEMA, AgentProviderError

root = Path(__file__).parent
schema = FINISH_ONLY_SCHEMA["properties"]
scope = SimpleNamespace(mode="STUDENT", practice_mode="GUIDED", duration_minutes=5)
cases = list(csv.DictReader((root/"cases.tsv").open(encoding="utf8"), delimiter="\t"))
stability = bool(os.getenv("STABILITY"))
recheck = bool(os.getenv("RECHECK"))
log = root/("recheck.jsonl" if recheck else "stability.jsonl" if stability else "results.jsonl")
done = {j["id"]: j for j in map(json.loads, log.read_text(encoding="utf8").splitlines())} if log.exists() else {}
if stability or recheck:
    records = (root/"results.jsonl").read_text(encoding="utf8").splitlines()
    done.update({r["id"]:r for r in map(json.loads, records) if "frozen" in r})


def call(key, prompt, fields):
    if key in done:
        return done[key]
    fmt = dict(type="object", required=list(fields), properties=fields)
    time.sleep(5)
    try:
        data, usage = generate_agent_json(prompt, fmt, 35, lambda x: x)
    except AgentProviderError as exc:
        print(key, exc.reason_code, flush=True)
        if exc.reason_code == "RATE_LIMITED_429":
            raise SystemExit(2)
        return None
    return dict(id=key, data=data, usage=usage)


def record(row):
    if row["id"] not in done:
        with log.open("a", encoding="utf8") as f:
            f.write(json.dumps(row, ensure_ascii=False)+"\n")
        print(row["id"],row.get("level","frozen"),flush=True)


def fetch(row):
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        db.read_only = True
        chunks = db.execute("""SELECT file_path,start_line,end_line,chunk_content,commit_hash,repo_url
            FROM code_chunks JOIN repositories r ON repo_id=r.id
            WHERE commit_hash LIKE %s AND file_path LIKE %s AND start_line=%s""",
            (row["repo"]+"%", "%/"+row["file"], int(row["start"]))).fetchall()
    assert len(chunks)==1
    path,lo,hi,text,sha,url = chunks[0]
    assert url.lower().rstrip("/").split("github.com/")[-1] in (
        "spring-guides/gs-rest-service","angel-raa/spring-security-jwt-authentication-and-authorization",
        "phamhuy273/jd-evidence-matching")
    return dict(file_path=path,line_start=lo,line_end=hi,snippet=text,origin="INITIAL_HIT",
                url=f"{url}/blob/{sha}/{path}#L{lo}-L{hi}")


def run(i,row):
    key = f"Q{i:02d}"
    src = fetch(row)
    sources = {"src-1":src}
    skill = {"331517b6":"REST API","f6670a91":"JWT","6725338d":"WebClient"}[row["repo"]]
    scope.skills_snapshot = [dict(skillKey="k",skillName=skill)]
    card = dict(id="q",skill_key="k",skill_name=skill,question=row["question"],
                evidence_level="intent_match",source_keys=["src-1"],limitations="")
    prompt = ("Hãy tạo đúng 1 concept đánh giá cho câu hỏi dưới đây. Chỉ dùng những ý đề hỏi. "
              "Dùng OBSERVED_CODE, có expected_core_points cụ thể, cách diễn đạt tương đương, "
              "misconception_signals và clarify_prompt trung lập không gợi đáp án.\n"
              +row["question"]+"\n"+src["snippet"])
    task = call(key,prompt,{"criteria":schema["cards"]["items"]["properties"]["criteria"]})
    if not task:
        return
    frozen = criteria.build_and_validate_criteria(card,{},sources,task["data"]["criteria"])
    if "frozen" in task:
        assert task["url"] == src["url"]
        frozen = task["frozen"]
    task.update(frozen=frozen,url=src["url"])
    record(task)
    if os.getenv("ONLY_CRITERIA"):
        return
    for n in range(1, 4 if stability else 2):
        for j,kind in enumerate(["correct","partial","wrong","uncertain","alternative"]):
            if recheck and (i,j+1) not in {(1,2),(9,5),(12,1)}:
                continue
            answer = row[kind]
            prompt = agent._build_prompt(scope,"ANSWER",dict(answer=answer,cardId="q"),
                {"k":card},sources,[card],[],agent.TurnBudget.for_kind("ANSWER"),["k"],"vi",True,frozen)
            response = call(f"{key}-{j+1}-{n}",prompt+"\nChỉ trả concept_observations cho câu hiện tại.",
                            {"concept_observations":schema["concept_observations"]})
            if response:
                obs = response["data"]["concept_observations"]
                review = assessment.evaluate_turn_answer(answer,frozen,obs,valid_sources={"src-1"})
                first = next(iter(review["concepts"]),{})
                response.update(level=first.get("level","UNAVAILABLE"),reason=first.get("reasonCode"),
                                action=first.get("nextAction"))
                record(response)


for index, case in enumerate(cases,1):
    if (stability and index%2) or (recheck and index not in (1,9,12)):
        continue
    run(index,case)
