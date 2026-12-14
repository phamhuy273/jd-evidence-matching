"""Exercise run_turn with a real public chunk, two branches and rollback in QA."""
import csv
import json
import os
from pathlib import Path

import psycopg
from engine.application.interview import agent, criteria
from engine.application.interview.grounding import content_sha256
from engine.infrastructure import interview_store

root = Path(__file__).parent
case = next(csv.DictReader((root / "cases.tsv").open(encoding="utf8"), delimiter="\t"))
baseline = next(r for r in map(json.loads, (root / "results.jsonl").read_text(encoding="utf8").splitlines())
                if r["id"] == "Q01")
db = psycopg.connect(os.environ["DATABASE_URL"])
cur = db.cursor()


def branch(second):
    cur.execute("""SELECT c.id,c.student_id,c.jd_id,j.revision,r.id,r.repo_url,r.commit_hash,
                   k.id,k.file_path,k.start_line,k.end_line,k.chunk_content
                   FROM candidates c JOIN job_descriptions j ON j.id=c.jd_id
                   JOIN users u ON u.id=c.student_id
                   JOIN candidate_repositories cr ON cr.candidate_id=c.id
                   JOIN repositories r ON r.id=cr.repo_id JOIN code_chunks k ON k.repo_id=r.id
                   WHERE u.email='evi-student1@example.test' AND c.status <> 'WITHDRAWN'
                   AND j.status='APPROVED' AND r.commit_hash LIKE '331517b6%'
                   AND k.file_path LIKE 'complete/%/GreetingController.java' AND k.start_line=15 LIMIT 1""")
    candidate,owner,jd,rev,repo,url,sha,chunk,path,lo,hi,code = cur.fetchone()
    assert url.lower().endswith("/spring-guides/gs-rest-service") and sha in baseline["url"]
    skill = dict(skillKey="k", skillName="REST API", category="BACKEND", importance="MANDATORY")
    cur.execute("""INSERT INTO interview_sessions
        (mode,owner_user_id,jd_id,candidate_id,jd_revision,snapshot_ids,index_version,
         assessment_version,skills_snapshot,selected_skill_keys,practice_mode)
        VALUES('STUDENT',%s,%s,%s,%s,%s,'qa','qa',%s,array['k'],'GUIDED') RETURNING id""",
        (owner,jd,candidate,rev,[repo],json.dumps([skill])))
    sid = str(cur.fetchone()[0])
    source = interview_store.register_source(cur,sid,None,repo_id=str(repo),commit_sha=sha,
        chunk_id=str(chunk),file_path=path,line_start=lo,line_end=hi,content_hash=content_sha256(code),
        snippet=code,origin="INITIAL_HIT",repo_url=url)
    assert source.source_key == "src-1"
    cur.execute("""INSERT INTO interview_cards(session_id,skill_key,skill_name,question,evidence_level,source_keys)
        VALUES(%s,'k','REST API',%s,'intent_match',array['src-1']) RETURNING id""",(sid,case["question"]))
    cid = str(cur.fetchone()[0])
    criteria.save_card_criteria(cur,sid,cid,baseline["frozen"])
    for idx,answer in enumerate([case["wrong"],case[second]]):
        cur.execute("UPDATE interview_sessions SET active_card_id=%s WHERE id=%s",(cid,sid))
        cur.execute("""INSERT INTO interview_turns(session_id,kind,request_key,request_hash)
                     VALUES(%s,'ANSWER',%s,'qa') RETURNING id""",(sid,str(idx)))
        tid = str(cur.fetchone()[0])
        scope = interview_store.load_verified_scope(cur,sid,"STUDENT",str(owner))
        out = agent.run_turn(cur,scope,tid,"ANSWER",dict(cardId=cid,answer=answer))
        result = out["payload_json"]["result"]
        review = result["review"]
        cur.execute("UPDATE interview_turns SET status='SUCCEEDED',answered_card_id=%s WHERE id=%s",(cid,tid))
        cid = out["active_card_id"]
        print(second,idx,review["reviewStatus"],[(c["level"],c["nextAction"]) for c in review["concepts"]],
              result["fallback_used"],out["approved_question"],flush=True)


try:
    for variant in ("wrong","correct"):
        branch(variant)
        db.rollback()
finally:
    db.rollback()
    db.close()
