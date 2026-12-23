"""Learning history contract. Database cases run only on explicitly selected QA."""
from datetime import date, timedelta
from types import SimpleNamespace as Scope
from uuid import uuid4
import os
import pytest
import psycopg

TODAY = date(2026, 12, 18)


def test_due_review_is_bounded_and_keeps_a_new_skill():
    from engine.application.interview.learning_planner import plan, due_in
    def record(level, days, **kw):
        return dict(level=level, assessed_at=TODAY-timedelta(days=days), **kw)
    state = {"Java": record("PARTIAL", 5), "SQL": record("MISCONCEPTION", 1),
             "ORM": record("UNDERSTOOD", 8), "Redis": record("UNDERSTOOD", 1)}
    assert list(plan(["Redis", "Java", "SQL", "ORM", "HTTP"], state, TODAY))[:3] == ["SQL","Java","HTTP"]
    assert list(plan(["Redis"], state, TODAY)) == ["Redis"]
    assert due_in(record("UNDERSTOOD", 2, needs_independent_retry=True)) == 3
    assert due_in(record("UNDERSTOOD", 2, transferred=True)) == 14
    assert due_in(record("UNDERSTOOD", 2)) == 7
    assert due_in(record("MISCONCEPTION", 1)) == 1


def test_unverified_or_unknown_topics_do_not_create_false_mastery():
    from engine.application.interview.learning_memory import observations
    summary = {"concepts":[dict(skillName="Database", conceptId="unknown.file", level="PARTIAL",
                                answerTurnId="t", sourceKeys=[], evidenceLevel="none"),
                           dict(skillName="Java", conceptId="other", level="INSUFFICIENT"),
                           dict(skillName="Java", conceptId="other", level="PARTIAL",reasonCode="SKIPPED")]}
    rows = observations(summary)
    assert len(rows) == 1
    assert rows[0]["concept_id"] == "" and rows[0]["evidence_kind"] == "theory"
    assert rows[0]["support"] == "UNKNOWN"


@pytest.fixture
def qa():
    if not os.getenv("EVI_LEARNING_QA"):
        pytest.skip("requires migrated isolated QA database")
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
        assert conn.info.dbname == "evi_qa"
        cur.execute("BEGIN")
        # Keep actual FK checks on observations, sessions and memory, stub unrelated account fixtures.
        cur.execute("CREATE SCHEMA test_learning")
        cur.execute("SET LOCAL search_path=test_learning,public")
        for table in ("interview_sessions","interview_sources","interview_cards","evi_dialogue",
                      "evi_native_tickets","practice_turn_reviews","interview_turns","practice_card_criteria"):
            cur.execute(f"CREATE TABLE {table} (LIKE public.{table} INCLUDING ALL)")
        cur.execute("CREATE TABLE users(id uuid PRIMARY KEY)")
        cur.execute("CREATE TABLE job_descriptions(id uuid, title text, level text)")
        cur.execute("CREATE TABLE interview_memory(session_id uuid references interview_sessions ON DELETE CASCADE, skill text,status text,topic text, primary key(session_id,skill))")
        from pathlib import Path
        folder = Path(__file__).resolve().parents[2]/"database/init"
        sql = "\n".join((folder/name).read_text(encoding="utf8") for name in ("10-LearningMemory.sql","11-LearningPath.sql"))
        cur.execute(sql)
        cur.execute(sql)
        yield cur
        conn.rollback()


def session(cur, owner, ago=0, status="COMPLETED"):
    cur.execute("INSERT INTO users VALUES (%s) ON CONFLICT DO NOTHING",(owner,))
    sid, jd = str(uuid4()),str(uuid4())
    cur.execute("""INSERT INTO interview_sessions(id,owner_user_id,mode,practice_mode,jd_id,candidate_id,
        jd_revision,snapshot_ids,index_version,assessment_version,status,updated_at)
        VALUES (%s,%s,'STUDENT','MOCK',%s,gen_random_uuid(),1,'{}','v','v',%s,now()-%s*interval '1 day')""",
        (sid,owner,jd,status,ago))
    cur.execute("INSERT INTO job_descriptions VALUES(%s,'Dev','Junior')",(jd,))
    return Scope(owner_user_id=owner,session_id=sid,jd_id=jd,mode="STUDENT",practice_mode="MOCK",
                 selected_skill_keys=[],snapshot_repos={},skills_snapshot=[
                 dict(skillKey="1", skillName="Java"),dict(skillKey="2", skillName="Database")])


def test_legacy_six_repeats_cannot_hide_an_older_topic(qa):
    from engine.application.interview.native import context
    from engine.application.interview.practice_pool import review_order
    owner = str(uuid4())
    for i in range(7):
        s = session(qa,owner,i+1)
        qa.execute("INSERT INTO interview_memory VALUES (%s,%s,%s,'private text')",
                   (s.session_id,"Database" if i==6 else "Java","Cần hiểu thêm" if i==6 else "Đã hiểu"))
    current = session(qa,owner)
    info,_ = context(qa,current,include_examples=False)
    assert info["skills"][0]["name"] == "Database"
    assert review_order(qa,current,["1","2"]) == ["2","1"]
    assert "private text" not in str(info)
    assert not context(qa,session(qa,str(uuid4())),include_examples=False)[0]["memory"]


def test_cross_channel_progress_deletion_and_opt_out(qa):
    from engine.application.interview import learning_memory as lm
    from engine.application.interview.native import context
    owner = str(uuid4())
    a,b,c = [session(qa,owner,i) for i in (4,2,0)]
    def finish(scope,summary):
        lm.record_finish(qa,scope,{"session_status":"COMPLETED","payload_json":{"result":{"summary":summary}}})
    first = dict(skillName="Database",conceptId="db.transaction_boundary",level="PARTIAL",
                 question="Transaction rollback khi nào?",answerTurnId="t",support="INDEPENDENT",sourceKeys=[],evidenceLevel="none")
    for _ in range(2):
        finish(a,dict(concepts=[first]))
    assert context(qa,b,include_examples=False)[0]["skills"][0]["name"] == "Database"
    second = dict(skill_name="Database",status_label="Đã hiểu",source_keys=[],next_step="private",
                  quotes=["sensitive"],concept_id="db.transaction_boundary",turn_ref="a1")
    native_summary = dict(items=[second],dialogue=[])
    finish(b,native_summary)
    second = native_summary["items"][0]
    assert second["previous_status"] == "Cần hiểu thêm"
    assert not second.get("transferred")
    qa.execute("SELECT count(*) FROM evi_learning_observations")
    assert qa.fetchone()[0] == 2
    qa.execute("UPDATE interview_sessions SET deleted_at=now() WHERE id=%s",(b.session_id,))
    assert lm.history(qa,c,["Database"])["Database"]["level"] == "PARTIAL"
    qa.execute("INSERT INTO evi_learning_preferences(owner_user_id,enabled) VALUES (%s,false)",(owner,))
    assert not lm.history(qa,c,["Database"])
    finish(c,dict(concepts=[first]))
    qa.execute("SELECT count(*) FROM evi_learning_observations")
    assert qa.fetchone()[0] == 1
    qa.execute("DELETE FROM interview_sessions WHERE id=%s",(a.session_id,))
    qa.execute("SELECT count(*) FROM evi_learning_observations")
    assert qa.fetchone()[0] == 0


def test_pending_and_wrong_skill_never_enter_learning_records():
    from engine.application.interview.practice_summary import build_practice_summary
    card = dict(id="c",skill_key="db",skill_name="Database",question="Transaction?",source_keys=[])
    review = dict(answer_turn_id="t", answered_card_id="c",review_status="PENDING",
                  review_json={"concepts":[dict(conceptId="db.transaction_boundary",
                                                skillName="Java",level="PARTIAL")]})
    assert not build_practice_summary([review],[card],{})["concepts"]
    review["review_status"] = "READY"
    assert not build_practice_summary([review],[card],{})["concepts"]


def test_new_example_must_match_operation_and_topic():
    from engine.application.interview.learning_planner import target_source, fingerprint
    old = "@Transactional public void saveUser() { users.save(item); }"
    sources = {"old":{"code":old},"new":{"code":old.replace("User","Account")},
               "wrong":{"code":old.replace("saveUser","deleteUser")}}
    state = dict(concept_id="db.transaction_boundary",operation="save",source_fingerprints=[fingerprint(old)])
    assert target_source(["old","wrong","new"],sources,state) == (False,"new")
    assert target_source(["old"],sources,state) == (True,"old")
    assert target_source(["wrong"],sources,state) is None


def test_memory_failure_preserves_session_summary(qa):
    from engine.application.interview.learning_memory import record_finish
    scope = session(qa,str(uuid4()))
    qa.execute("ALTER TABLE interview_memory ADD CONSTRAINT force_write_failure CHECK (false)")
    summary = dict(headline="Done",concepts=[dict(skillName="Java",answerTurnId="t",level="PARTIAL",
                                               evidenceLevel="none",conceptId="other")])
    record_finish(qa,scope,dict(session_status="COMPLETED",payload_json={"result":{"summary":summary}}))
    qa.execute("SELECT count(*) FROM interview_memory")
    assert qa.fetchone()[0] == 0 and summary["headline"]=="Done"
    qa.execute("SELECT count(*) FROM evi_learning_observations")
    assert qa.fetchone()[0]==0


def test_same_skill_two_topics_and_exclusion(qa):
    from engine.application.interview.learning_memory import record_finish, history
    owner = str(uuid4())
    a,b = session(qa,owner,3),session(qa,owner)
    for s in (a,b):
        s.skills_snapshot = [dict(skillName="Spring",skillKey="1")]
    base = dict(skillName="Spring",answerTurnId="t",evidenceLevel="none",support="INDEPENDENT")
    summary = dict(concepts=[dict(base,conceptId="db.transaction_boundary",question="Rollback?",level="PARTIAL"),
                             dict(base,conceptId="spring.request_param_default",question="RequestParam?",level="UNDERSTOOD")])
    record_finish(qa,a,dict(session_status="COMPLETED",payload_json={"result":{"summary":summary}}))
    assert history(qa,b,["Spring"])["Spring"]["concept_id"]=="db.transaction_boundary"
    qa.execute("UPDATE evi_learning_observations SET excluded_at=now() WHERE level='PARTIAL'")
    assert history(qa,b,["Spring"])["Spring"]["level"]=="UNDERSTOOD"
    qa.execute("SELECT count(*) FROM interview_memory")
    assert qa.fetchone()[0]==0


def typed_answer(cur,scope):
    from psycopg.types.json import Jsonb
    cur.execute("""INSERT INTO interview_cards(session_id,skill_key,skill_name,question,evidence_level)
        VALUES (%s,'2','Database','Transaction rollback khi nào?','none') RETURNING id""",(scope.session_id,))
    card = cur.fetchone()[0]
    cur.execute("""INSERT INTO interview_turns(session_id,kind,status,request_key,request_hash,payload_json,answered_card_id,created_at)
        VALUES (%s,'ANSWER','SUCCEEDED','k','h',%s,%s,clock_timestamp()) RETURNING id""",
        (scope.session_id,Jsonb({"answer":"Khi cập nhật lỗi thì rollback."}),card))
    turn = cur.fetchone()[0]
    cur.execute("""INSERT INTO practice_turn_reviews(session_id,answer_turn_id,answered_card_id,review_status,review_json)
        VALUES (%s,%s,%s,'READY',%s)""",(scope.session_id,turn,card,Jsonb({"concepts":[
        dict(conceptId="db.transaction_boundary",skillName="Database",level="PARTIAL",support="INDEPENDENT",
             evidenceLevel="none",sourceKeys=[],missingPart="atomicity")]})))


def live_answer(cur,scope,name):
    from psycopg.types.json import Jsonb
    repo = str(uuid4())
    sha = "a"*40
    scope.snapshot_repos[repo]=("https://example.org/test",sha)
    key = "src1"
    code = "@Transactional public void "+name+"() { repository.save(item); }"
    cur.execute("""INSERT INTO interview_sources(session_id,source_key,repo_id,commit_sha,file_path,
           line_start,line_end,content_hash,snippet,origin)
        VALUES (%s,'src1',%s,%s,'Test.java',1,1,'test',%s,'INITIAL_HIT')""",(scope.session_id,repo,sha,code))
    cur.execute("""INSERT INTO interview_cards(session_id,skill_key,skill_name,question,evidence_level,source_keys)
        VALUES (%s,'2','Database','Rollback?','intent_match','{src1}')""",(scope.session_id,))
    meta = Jsonb(dict(skill="Database",source_keys=[key],phase="deep",question_id="live"))
    for role,body in (("evi","Test.java rollback transaction khi nào?"),("student","Rollback khi thất bại.")):
        cur.execute("INSERT INTO evi_dialogue(session_id,role,body,turn_meta) VALUES (%s,%s,%s,%s)",
                    (scope.session_id,role,body,meta))


def test_typed_live_transfer_and_mixed_finish(qa):
    from engine.application.interview import native_review, agent, practice_summary, learning_memory
    from engine.application.interview.native import context
    from engine.application.interview.practice_pool import review_order
    owner = str(uuid4())
    a,b,c,d = [session(qa,owner,i) for i in (7,5,3,0)]
    typed_answer(qa,a)
    assert native_review.finish(qa,a,{}) is None
    summary = practice_summary.build_practice_summary(agent._load_ordered_reviews(qa,a.session_id),
        agent._load_session_cards_summary(qa,a.session_id),{})
    learning_memory.record_finish(qa,a,dict(session_status="COMPLETED",payload_json={"result":{"summary":summary}}))
    def review(prompt,schema,timeout,parse):
        return parse(dict(headline="OK",items=[dict(skill_name="Database",status_label="Đã hiểu",
            concept_id="db.transaction_boundary",source_keys=["src1"],answer_ids=[1],takeaway="ok",next_step="more")])),{}
    for scope,method in ((b,"saveUser"),(c,"saveAccount")):
        live_answer(qa,scope,method)
        info,_ = context(qa,scope,include_examples=False)
        assert next(row for row in info["skills"] if row["name"]=="Database")["preferred"]=="src1"
        outcome = native_review.finish(qa,scope,{},review)
        learning_memory.record_finish(qa,scope,outcome)
        item = outcome["payload_json"]["result"]["summary"]["items"][0]
        assert item["transferred"] == (scope is c), learning_memory.history(qa,d,["Database"])
        assert item["previous_status"] == ("Cần hiểu thêm" if scope is b else "Đã hiểu")
    assert review_order(qa,d,["2","1"]) == ["1","2"]
    live_answer(qa,d,"saveCustomer")
    typed_answer(qa,d)
    outcome = native_review.finish(qa,d,{},review)
    learning_memory.record_finish(qa,d,outcome)
    qa.execute("SELECT count(*) FROM evi_learning_observations WHERE session_id=%s",(d.session_id,))
    assert qa.fetchone()[0]==1


def test_greeting_then_manual_uses_validated_card_reviews(qa):
    from engine.application.interview import native_review
    a = session(qa,str(uuid4()))
    qa.execute("INSERT INTO evi_dialogue(session_id,role,body) VALUES (%s,'evi','Xin chào')",(a.session_id,))
    typed_answer(qa,a)
    def unexpected(*args):
        raise AssertionError("Native greeting must not override the graded text review")
    assert native_review.finish(qa,a,{},unexpected) is None


def test_disabled_and_employer_access_never_consume_history(qa,monkeypatch):
    from engine.application.interview.learning_memory import history,record_finish
    owner = str(uuid4())
    a,b = session(qa,owner,1), session(qa,owner)
    qa.execute("INSERT INTO interview_memory VALUES (%s,'Java','Cần hiểu thêm','')",(a.session_id,))
    b.mode="EMPLOYER"
    assert not history(qa,b,["Java"])
    b.mode="STUDENT"
    monkeypatch.setenv("EVI_LEARNING_READ","false")
    assert not history(qa,b,["Java"])
    monkeypatch.setenv("EVI_LEARNING_WRITE","false")
    record_finish(qa,b,dict(session_status="COMPLETED",payload_json={"result":{"summary":{
        "concepts":[dict(skillName="Java",conceptId="x",level="PARTIAL",answerTurnId="t",evidenceLevel="none")]}}}))
    qa.execute("SELECT count(*) FROM evi_learning_observations")
    assert qa.fetchone()[0]==0


def test_history_keeps_approved_aliases_but_not_different_skills(qa):
    from engine.application.interview.learning_memory import history
    owner = str(uuid4())
    a,b = session(qa,owner,1),session(qa,owner)
    qa.execute("INSERT INTO interview_memory VALUES (%s,'REST API','Cần hiểu thêm','')",(a.session_id,))
    assert history(qa,b,["rest api","REST API testing"])["rest api"]["level"]=="PARTIAL"
    assert not history(qa,b,["REST API testing"])


def test_topic_without_evidence_cannot_confirm_transfer():
    from engine.application.interview.learning_memory import observations
    bad = dict(skillName="Database",question="Rollback?",answerTurnId="t",level="UNDERSTOOD",
               conceptId="db.transaction_boundary",evidenceLevel="intent_match",sourceKeys=[])
    assert observations({"concepts":[bad]})==[]
    assert observations({"items":[{"skill_name":"Java","status_label":"Đã hiểu"}]})==[]


def test_real_finish_worker_persists_typed_review_once(qa,monkeypatch):
    from contextlib import nullcontext
    from psycopg.types.json import Jsonb
    from engine.application.workflows import interview_tasks as worker
    a = session(qa,str(uuid4()),status="ACTIVE")
    typed_answer(qa,a)
    repo = uuid4()
    qa.execute("CREATE TABLE repositories(id uuid,repo_url text,commit_hash text)")
    qa.execute("INSERT INTO repositories VALUES (%s,'https://example.org/test',%s)",(repo,"a"*40))
    qa.execute("CREATE TABLE candidates AS SELECT candidate_id AS id,'ACTIVE' AS status FROM interview_sessions")
    qa.execute("ALTER TABLE job_descriptions ADD COLUMN revision bigint DEFAULT 1, ADD COLUMN status text DEFAULT 'APPROVED'")
    qa.execute("UPDATE interview_sessions SET snapshot_ids=%s,skills_snapshot=%s",([repo],Jsonb(a.skills_snapshot)))
    qa.execute("""INSERT INTO interview_turns(session_id,kind,request_key,request_hash)
                  VALUES (%s,'FINISH','finish','h') RETURNING id""",(a.session_id,))
    tid = str(qa.fetchone()[0])
    monkeypatch.setenv("EVI_PRACTICE_ASSESSMENT_ENABLED","true")
    monkeypatch.setattr(worker.postgres,"connect",lambda: nullcontext(qa.connection))
    monkeypatch.setattr(worker.runs,"heartbeat",lambda *_: nullcontext())
    def model(*args):
        return {"action":"FINISH","summary":{"headline":"Reviewed","items":[]}},{}
    assert worker.execute_turn(tid,0,llm_fn=model)
    assert not worker.execute_turn(tid,0,llm_fn=model)
    qa.execute("""SELECT s.status,o.level,o.concept_id FROM interview_sessions s
                  JOIN evi_learning_observations o ON s.id=o.session_id""")
    assert qa.fetchall()==[("COMPLETED","PARTIAL","db.transaction_boundary")]


def test_backfill_is_dry_by_default_keeps_assessment_date_and_skips_opt_out(qa):
    from engine.application.interview.backfill_learning import backfill
    a,b = session(qa,str(uuid4()),30),session(qa,str(uuid4()),7)
    for s in (a,b):
        typed_answer(qa,s)
        qa.execute("UPDATE interview_sessions SET skills_snapshot=%s WHERE id=%s",
                   (psycopg.types.json.Jsonb(s.skills_snapshot),s.session_id))
    qa.execute("INSERT INTO evi_learning_preferences VALUES (%s,false)",(b.owner_user_id,))
    assert backfill(qa)==1
    qa.execute("SELECT count(*) FROM evi_learning_observations")
    assert qa.fetchone()==(0,)
    assert backfill(qa,apply=True)==1
    assert backfill(qa,apply=True)==0
    qa.execute("""SELECT s.id::text,o.assessed_at=s.updated_at FROM interview_sessions s
                  JOIN evi_learning_observations o ON s.id=o.session_id""")
    assert qa.fetchall()==[(a.session_id,True)]


def test_typed_plan_replaces_generic_prompt_with_grounded_review_and_reason():
    from engine.application.interview.practice_quality import prepare_cards
    code = "@Transactional public void saveUser() { repository.save(user); }"
    sources = {"s":dict(file_path="UserService.java",line_start=18,snippet=code)}
    card = dict(skill_key="1",skill_name="Database",source_keys=["s"],
                question="Trong UserService.java, hàm saveUser hoạt động thế nào?")
    review = dict(source_key="s",concept_id="db.transaction_boundary",topic="Biên giao dịch",
                  repeated=True,reason="Đến lượt ôn lại",challenge="explain")
    ev = {"1":dict(source_keys=["s"],evidence_level="intent_match",review=review)}
    prepare_cards([card],ev,sources,False)
    assert "giao dịch" in card["question"].lower()
    assert "UserService.java" in card["question"] and card["source_keys"]==["s"]
    assert "Đến lượt ôn lại" in card["purpose"] and "ví dụ cũ" in card["purpose"]
    assert card["raw_criteria"] is None


def test_plan_defers_unrelated_source_and_unknown_skill_has_no_prompt():
    from engine.application.interview.learning_planner import target_source
    assert target_source(["x"],{"x":{"code":"saveUser() {}"}},{"concept_id":"db.transaction_boundary"}) is None
    assert target_source(["x"],{"x":{"code":"saveUser() {}"}},{"concept_id":"unknown.id"}) is None


def test_unavailable_history_cannot_block_rotation(qa):
    from engine.application.interview.practice_pool import practice_pool
    a=session(qa,str(uuid4()))
    qa.execute("CREATE TABLE repositories(id uuid,repo_url text)")
    qa.execute("ALTER TABLE evi_learning_preferences RENAME COLUMN enabled TO unavailable")
    hits = [dict(file_path="Test.java",source_url=str(i),evidence_role="handler") for i in range(2)]
    assert practice_pool(qa,a,"Java",hits)==hits
    qa.execute("SELECT 1")
    assert qa.fetchone()==(1,)


def test_http_failure_question_has_stable_id_and_requires_both_signals():
    from engine.application.interview.rubric import match_curated_core
    from engine.application.interview.learning_planner import target_source
    question = "Trong Api.java, lỗi HTTP 500 khác lỗi kết nối thế nào?"
    code = "client.retrieve().onStatus(httpError).onErrorMap(ConnectionException.class, fail)"
    entry = match_curated_core("Java",question,code)
    assert entry and entry["concept_id"]=="http.failure_modes"
    assert match_curated_core("Java","Hàm kết nối làm gì?",code) is None
    previous = dict(concept_id="http.failure_modes",operation="unknown")
    assert target_source(["a"],{"a":{"code":"connection.close();"}},previous) is None
    assert target_source(["b"],{"b":{"code":code}},previous)==(False,"b")


def test_same_method_with_minor_edits_cannot_count_as_a_new_example():
    from engine.application.interview.learning_planner import fingerprint, target_source
    code = "@Transactional public void saveUser() { repository.save(user); }"
    state = dict(concept_id="db.transaction_boundary",operation="save",source_fingerprints=[fingerprint(code)])
    assert target_source(["new"],{"new":{"code":code.replace("repository","db")}},state)==(True,"new")


def test_unsupported_or_ambiguous_cross_topic_judgments_are_not_progress():
    from engine.application.interview.learning_memory import observations
    base = dict(skillName="Java",answerTurnId="t",evidenceLevel="none",level="UNDERSTOOD")
    assert observations(dict(concepts=[dict(base,conceptId="x",support="UNSUPPORTED")]))==[]
    assert observations(dict(concepts=[dict(base,conceptId="x"),dict(base,conceptId="y",level="PARTIAL")]))==[]


def test_delete_uses_owning_schema_even_with_another_search_path(qa):
    from engine.application.interview.learning_memory import record_finish
    s = session(qa,str(uuid4()))
    summary = dict(concepts=[dict(skillName="Java",conceptId="x",level="PARTIAL",
                                  answerTurnId="t",evidenceLevel="none")])
    record_finish(qa,s,dict(session_status="COMPLETED",payload_json={"result":{"summary":summary}}))
    qa.execute("SELECT count(*) FROM evi_learning_observations")
    assert qa.fetchone()==(1,)
    qa.execute("SET LOCAL search_path=public")
    qa.execute("UPDATE test_learning.interview_sessions SET deleted_at=now() WHERE id=%s",(s.session_id,))
    for table in ("interview_memory","evi_learning_observations"):
        qa.execute(f"SELECT count(*) FROM test_learning.{table}")
        assert qa.fetchone()==(0,)


def finished(cur, scope, *concepts):
    from engine.application.interview.learning_memory import record_finish
    summary = dict(concepts=list(concepts))
    record_finish(cur,scope,dict(session_status="COMPLETED",payload_json={"result":{"summary":summary}}))
    return summary["concepts"]


WRONG = dict(skillName="Java",conceptId="java.pool",title="Giới hạn luồng",level="INSUFFICIENT",answerTurnId="t",
             reasonCode="NEEDS_CLARIFICATION",possibleContradiction="Bạn nói pool tự tăng vô hạn, mã đặt tối đa 8.",
             evidenceLevel="intent_match",sourceKeys=[],support="INDEPENDENT")


def test_one_wrong_answer_is_remembered_and_closed_only_by_a_retest(qa):
    from engine.application.interview.learning_memory import history, learning_path
    from engine.application.interview.learning_planner import focus_for, plan
    owner = str(uuid4())
    a,b,c = [session(qa,owner,i) for i in (5,3,0)]
    finished(qa,a,WRONG)
    row = history(qa,b,["Java"])["Java"]
    assert (row["level"],row["conflict"],row["focus_title"]) == ("PARTIAL",True,"Giới hạn luồng")
    focus = focus_for(row,plan(["Java"],{"Java":row})["Java"])
    assert "tối đa 8" in focus["note"]
    path = learning_path(qa,owner,["Java","Database"])
    assert path["next"][0]["skillName"]=="Java" and path["next"][0]["topic"]=="Giới hạn luồng"
    assert path["untried"]==["Database"] and path["skills"][0]["topics"][0]["sessionId"]==a.session_id
    # Doing well on another idea does not close the old gap.
    good = dict(skillName="Java",level="UNDERSTOOD",answerTurnId="t",evidenceLevel="none",support="INDEPENDENT")
    finished(qa,b,dict(good,conceptId="java.streams",title="Stream"))
    assert history(qa,c,["Java"])["Java"]["focus_title"]=="Giới hạn luồng"
    item, = finished(qa,c,dict(good,conceptId=focus["concept_id"],title=focus["title"]))
    assert item["previous_status"]=="Cần hiểu thêm" and not item["transferred"]
    after = history(qa,session(qa,owner),["Java"])["Java"]
    assert after["level"]=="UNDERSTOOD"


def test_path_hides_other_owners_and_respects_exclusion_and_opt_out(qa):
    from engine.application.interview.learning_memory import learning_path
    owner = str(uuid4())
    finished(qa,session(qa,owner,1),WRONG)
    assert not learning_path(qa,str(uuid4()),["Java"])["skills"]
    qa.execute("UPDATE evi_learning_observations SET excluded_at=now()")
    assert not learning_path(qa,owner,["Java"])["skills"]
    qa.execute("UPDATE evi_learning_observations SET excluded_at=NULL")
    assert learning_path(qa,owner,["Java"])["skills"]
    qa.execute("INSERT INTO evi_learning_preferences VALUES (%s,false)",(owner,))
    path = learning_path(qa,owner,["Java"])
    assert not path["skills"] and not path["next"]


def pending_answer(cur, scope, text, key):
    from psycopg.types.json import Jsonb
    from engine.application.interview.criteria import build_and_validate_criteria
    question = "Khách bấm gửi hai lần. Transaction rollback khi nào?"
    cur.execute("""INSERT INTO interview_cards(session_id,skill_key,skill_name,question,evidence_level)
        VALUES (%s,'2','Database',%s,'none') RETURNING id""",(scope.session_id,question))
    card = cur.fetchone()[0]
    frozen = build_and_validate_criteria(dict(skill_name="Database",question=question,evidence_level="none"),{},{})
    cur.execute("INSERT INTO practice_card_criteria(session_id,card_id,question_kind,criteria_json) VALUES (%s,%s,'EXPLAIN',%s)",
                (scope.session_id,card,Jsonb(frozen)))
    cur.execute("""INSERT INTO interview_turns(session_id,kind,status,request_key,request_hash,payload_json,answered_card_id,created_at)
        VALUES (%s,'ANSWER','SUCCEEDED',%s,'h',%s,%s,clock_timestamp()) RETURNING id""",
        (scope.session_id,key,Jsonb({"answer":text}),card))
    return cur.fetchone()[0], frozen["concepts"][0]["conceptId"]


def test_missing_reviews_are_filled_at_the_end_and_survive_overload(qa):
    from engine.application.interview import deferred_review as dr
    from engine.application.interview.agent import _load_ordered_reviews
    scope = session(qa,str(uuid4()),status="ACTIVE")
    scope.language = "vi"
    lost, cid = pending_answer(qa,scope,"Rollback khi có lỗi giữa chừng.","a")
    pending_answer(qa,scope,"Em không biết câu này.","b")
    # One review was already recorded as unavailable while the provider was overloaded.
    qa.execute("""INSERT INTO practice_turn_reviews(session_id,answer_turn_id,review_status) VALUES (%s,%s,'UNAVAILABLE')""",
               (scope.session_id,lost))
    def down(*_):
        raise dr.AgentProviderError("PROVIDER_ERROR","503")
    with pytest.raises(dr.ReviewUnavailable):
        dr.complete(qa,scope,{},final=False,caller=down)
    calls = []
    def model(prompt,schema,seconds,parse):
        calls.append(prompt)
        assert "không biết câu này" not in prompt
        return parse({"reviews":[{"answer_id":1,"concept_observations":[dict(concept_id=cid,proposed_level="UNDERSTOOD",
            answer_evidence="Rollback khi có lỗi giữa chừng.",correct_part="Nêu đúng rollback")]}]}),{"attempts":1}
    assert dr.complete(qa,scope,{},caller=model)["model_calls"]==1
    qa.execute("UPDATE practice_turn_reviews r SET answered_card_id=t.answered_card_id FROM interview_turns t WHERE t.id=r.answer_turn_id")
    rows = _load_ordered_reviews(qa,scope.session_id)
    assert [r["review_json"]["concepts"][0]["level"] for r in rows]==["UNDERSTOOD","PARTIAL"]
    dr.complete(qa,scope,{},caller=model)
    assert len(calls)==1


def test_last_attempt_records_unavailable_instead_of_looping(qa):
    from engine.application.interview import deferred_review as dr
    scope = session(qa,str(uuid4()),status="ACTIVE")
    scope.language = "vi"
    pending_answer(qa,scope,"Rollback khi có lỗi giữa chừng.","a")
    def down(*_):
        raise dr.AgentProviderError("PROVIDER_ERROR","503")
    dr.complete(qa,scope,{},final=True,caller=down)
    qa.execute("SELECT review_status FROM practice_turn_reviews")
    assert qa.fetchall()==[("UNAVAILABLE",)]


def test_plan_opens_each_prepared_skill_after_two_questions():
    from engine.application.interview.agent import _advance, _stay_on_skill
    cards = [dict(id=k,skill_key=k,origin_turn_kind="PREPARE",question=k) for k in ("java","sql","jwt")]
    class Cur:
        visited = []
        def execute(self,*_): pass
        def fetchall(self): return [(v,) for v in self.visited]
    cur, scope = Cur(), Scope(session_id="s",active_card_id="java")
    assert _stay_on_skill(cards,cards[0]) and _advance(cur,scope,"ANSWER",{},cards,cards[0]) is None
    follow = dict(id="java2",skill_key="java",origin_turn_kind="ANSWER",question="java2")
    cards.append(follow)
    cur.visited = ["java"]
    out = _advance(cur,scope,"ANSWER",{"answer":"x"},cards,follow)
    assert out["active_card_id"]=="sql" and out["answered_card_id"]=="java2"
    assert _advance(cur,scope,"SKIP",{},cards,cards[1])["active_card_id"]=="jwt"
    assert _advance(cur,scope,"SWITCH_SKILL",{"skillKey":"jwt"},cards,None)["active_card_id"]=="jwt"
    cur.visited = ["java","java2","sql","jwt"]
    assert _advance(cur,scope,"ANSWER",{},cards,follow) is None


@pytest.mark.parametrize("text,bad",[("Đúng rồi. Máy chủ mất điện, dữ liệu ra sao?",True),
                                      ("Máy chủ vừa mất điện. Đoạn mã trong A.java phản ứng ra sao?",False)])
def test_next_question_never_grades_the_last_answer(text,bad):
    from engine.application.interview.response_guard import reveals_verdict
    assert reveals_verdict(text)==bad


def test_report_mentions_an_earlier_mistake_after_a_later_right_answer():
    from engine.application.interview.practice_summary import build_practice_summary
    cards = [dict(id=i,skill_key="j",skill_name="Java",question=i,source_keys=[],evidence_level="none",origin_turn_kind="ANSWER") for i in "ab"]
    base = dict(conceptId="java.pool",title="Giới hạn luồng",support="INDEPENDENT")
    rows = [dict(answer_turn_id=i,answered_card_id=i,review_status="READY",review_json={"concepts":[dict(base,**c)]}) for i,c in
            (("a",dict(level="INSUFFICIENT",possibleContradiction="Pool không tăng vô hạn.")),("b",dict(level="UNDERSTOOD",correctPart="Tối đa 8.")))]
    concept, = build_practice_summary(rows,cards,{})["concepts"]
    assert concept["displayLabel"]=="Đã hiểu ở câu sau" and concept["earlierContradiction"]=="Pool không tăng vô hạn."


def test_equal_gaps_follow_the_order_shown_to_the_student():
    from engine.application.interview.learning_planner import plan
    row = dict(level="PARTIAL",assessed_at=TODAY)
    past = {"Docker":row,"REST API":row}
    assert [n for n in plan(["REST API","Node","Docker"],past,TODAY) if n in past]==["Docker","REST API"]
