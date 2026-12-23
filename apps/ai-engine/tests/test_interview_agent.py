"""Unit tests for Evi Agent loop, budget limits, schema repair, grounding clamps, and worker recovery."""

from contextlib import contextmanager
from types import SimpleNamespace
import json
import pytest

from engine.application.interview import agent, tools
from engine.application.interview.budget import TurnBudget
from engine.application.interview.contracts import SessionScope, ToolResult, VerifiedSource
from engine.application.workflows import interview_tasks
from engine.infrastructure import gemini_agent, interview_store

SHA_1 = "331517b6d0d187f470523a4386d3ad915cdd5408"
REPO_1 = "af52936c-aaba-4609-87ce-fd6a3919ead9"
URL_1 = "https://github.com/spring-guides/gs-rest-service"


def _scope(mode="EMPLOYER", practice_mode="INTERVIEW"):
    skills = (
        {
            "skillKey": "rev-3-0",
            "skillIndex": 0,
            "skillName": "REST API",
            "category": "BACKEND",
            "importance": "MANDATORY",
            "originalContext": "Xây dựng REST API",
            "alternativeGroup": None,
        },
        {
            "skillKey": "rev-3-1",
            "skillIndex": 1,
            "skillName": "JWT",
            "category": "SECURITY",
            "importance": "PREFERRED",
            "originalContext": "Xác thực JWT",
            "alternativeGroup": None,
        },
    )
    return SessionScope(
        session_id="00000000-0000-0000-0000-000000000101",
        mode=mode,
        owner_user_id="00000000-0000-0000-0000-000000000201",
        organization_id="00000000-0000-0000-0000-000000000301" if mode == "EMPLOYER" else None,
        jd_id="00000000-0000-0000-0000-000000000401",
        candidate_id="00000000-0000-0000-0000-000000000501",
        evaluation_id="00000000-0000-0000-0000-000000000601" if mode == "EMPLOYER" else None,
        jd_revision=3,
        snapshot_ids=(REPO_1,),
        snapshot_repos={REPO_1: (URL_1, SHA_1)},
        skills_snapshot=skills,
        selected_skill_keys=("rev-3-0", "rev-3-1"),
        index_version="v1",
        assessment_version="enterprise-evidence-v10.5",
        status="PREPARING",
        version=1,
        duration_minutes=10,
        language="vi",
        practice_mode=practice_mode,
    )


def test_turn_budget_enforces_caps_and_deduplicates_calls():
    b = TurnBudget.for_kind("FOLLOW_UP")
    assert b.max_model_calls == 4 and b.max_tool_calls == 2

    ok, err = b.can_call_tool("find_symbol", {"source_key": "src-1", "symbol_name": "Greeting"})
    assert ok and err is None
    b.record_tool_call("find_symbol", {"source_key": "src-1", "symbol_name": "Greeting"})

    dup, err_dup = b.can_call_tool("find_symbol", {"symbol_name": "Greeting", "source_key": "src-1"})
    assert not dup and err_dup == "DUPLICATE_TOOL_CALL"

    b.record_tool_call("read_context", {"source_key": "src-1"})
    over, err_over = b.can_call_tool("find_symbol", {"source_key": "src-1", "symbol_name": "Other"})
    assert not over and err_over == "TOOL_BUDGET_EXCEEDED"


def test_validate_decision_blocks_unknown_tools():
    with pytest.raises(ValueError):
        agent._validate_decision({"action": "call_tool", "tool": "run_shell"})
    with pytest.raises(ValueError):
        agent._validate_decision({"action": "delete_db"})


def test_gemini_agent_repairs_schema_once_and_counts_tokens(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-unit-key")
    monkeypatch.setenv("EVI_AGENT_MODELS", "gemini-3.1-flash-lite,gemini-3.5-flash-lite")

    calls = []

    class FakeResp:
        def __init__(self, status_code, body):
            self.status_code = status_code
            self.ok = status_code == 200
            self._body = body

        def json(self):
            return self._body

    def fake_post(url, headers=None, json=None, timeout=None):
        calls.append((url, timeout))
        if len(calls) == 1:
            return FakeResp(
                200,
                {
                    "candidates": [{"content": {"parts": [{"text": "{bad-json"}]}}],
                    "usageMetadata": {"promptTokenCount": 50, "candidatesTokenCount": 10},
                },
            )
        return FakeResp(
            200,
            {
                "modelVersion": "gemini-3.1-flash-lite",
                "candidates": [{"content": {"parts": [{"text": '{"action": "finish", "cards": []}'}]}}],
                "usageMetadata": {"promptTokenCount": 60, "candidatesTokenCount": 20},
            },
        )

    monkeypatch.setattr(gemini_agent.requests, "post", fake_post)
    parsed, usage = gemini_agent.generate_agent_json(
        "prompt", gemini_agent.AGENT_DECISION_SCHEMA, 12.0, agent._validate_decision
    )
    assert parsed["action"] == "finish"
    assert len(calls) == 2
    assert usage["input_tokens"] == 110 and usage["output_tokens"] == 30


def test_agent_loop_observation_drives_followup_and_clamps_unverified_fields(monkeypatch):
    events_log = []
    inserted_cards = []
    private_notes = []

    class AgentCursor:
        def __init__(self):
            self._rows = []

        def execute(self, sql, params=None):
            if "FROM interview_sources" in sql:
                self._rows = []
            elif "FROM interview_cards" in sql and "COALESCE(MAX(display_order)" in sql:
                self._rows = [(-1,)]
            elif "FROM interview_cards" in sql:
                self._rows = []
            elif "INSERT INTO interview_cards" in sql:
                inserted_cards.append(params)
                self._rows = [("00000000-0000-0000-0000-000000000901",)]
            elif "INSERT INTO interview_card_private_notes" in sql:
                private_notes.append(params)
                self._rows = []
            else:
                self._rows = []

        def fetchall(self):
            return list(self._rows)

        def fetchone(self):
            return self._rows[0] if self._rows else None

    src_initial = VerifiedSource(
        source_key="src-1",
        source_id="id-1",
        repo_id=REPO_1,
        commit_sha=SHA_1,
        chunk_id="c-1",
        file_path="complete/GreetingController.java",
        line_start=15,
        line_end=18,
        content_hash="h1",
        snippet="public Greeting greeting() { return new Greeting(1, \"x\"); }",
        origin="INITIAL_HIT",
        source_url=f"{URL_1}/blob/{SHA_1}/complete/GreetingController.java#L15-L18",
    )
    src_symbol = VerifiedSource(
        source_key="src-2",
        source_id="id-2",
        repo_id=REPO_1,
        commit_sha=SHA_1,
        chunk_id="c-2",
        file_path="complete/Greeting.java",
        line_start=3,
        line_end=3,
        content_hash="h2",
        snippet="public record Greeting(long id, String content) {}",
        origin="FIND_SYMBOL",
        source_url=f"{URL_1}/blob/{SHA_1}/complete/Greeting.java#L3-L3",
    )

    monkeypatch.setattr(
        tools,
        "read_evidence",
        lambda cur, scope, tid, sk: ToolResult(
            tool="read_evidence",
            status="OK" if sk == "rev-3-0" else "EMPTY",
            sources=[src_initial] if sk == "rev-3-0" else [],
            metadata={"evidence_level": "intent_match" if sk == "rev-3-0" else "none"},
        ),
    )
    monkeypatch.setattr(
        tools,
        "find_symbol",
        lambda cur, scope, tid, sk, sym: ToolResult(
            tool="find_symbol", status="OK", sources=[src_symbol], metadata={"symbol": sym}
        ),
    )
    monkeypatch.setattr(
        interview_store,
        "append_event",
        lambda cur, sid, tid, **kw: events_log.append(kw) or len(events_log),
    )

    prompts_seen = []

    def fake_llm(prompt, schema, remaining, validate):
        prompts_seen.append(prompt)
        if len(prompts_seen) == 1:
            return validate({"action": "call_tool", "tool": "find_symbol", "source_key": "src-1", "symbol_name": "Greeting"}), {
                "input_tokens": 100,
                "output_tokens": 20,
            }
        # Propose fabricated source_key src-999 and inflated evidence_level for JWT (which is 'none')
        return validate(
            {
                "action": "finish",
                "cards": [
                    {
                        "skill_key": "rev-3-0",
                        "question": "Record Greeting dùng cấu trúc gì?",
                        "evidence_level": "intent_match",
                        "source_keys": ["src-2", "src-999-fabricated"],
                        "listening_points": ["Record immutable", "Hai trường id và content"],
                    },
                    {
                        "skill_key": "rev-3-1",
                        "question": "Bạn triển khai JWT như thế nào?",
                        "evidence_level": "intent_match",
                        "source_keys": ["src-999-fabricated"],
                    },
                ],
            }
        ), {"input_tokens": 120, "output_tokens": 40}

    outcome = agent.run_turn(AgentCursor(), _scope(mode="EMPLOYER"), "turn-1", "PREPARE", {}, llm_fn=fake_llm)
    assert outcome["session_status"] == "PARTIAL"
    # The first answer lacks a card for one skill, so exactly one repair is requested.
    assert len(prompts_seen) == 3
    assert "INCOMPLETE_CARDS" in prompts_seen[-1]
    assert "src-2" in prompts_seen[1]
    assert [e["tool"] for e in events_log] == ["read_evidence", "read_evidence", "find_symbol"]
    # Verify fabricated source_key removed and JWT clamped to 'none'
    assert inserted_cards[0][7] == ["src-2"]
    assert inserted_cards[1][6] == "none" and inserted_cards[1][7] == []
    assert len(private_notes) == 2


def test_student_turn_never_writes_private_notes(monkeypatch):
    private_notes = []

    class StudentCur:
        def execute(self, sql, params=None):
            if "INSERT INTO interview_card_private_notes" in sql:
                private_notes.append(params)
                self._rows = []
            elif "FROM interview_sources" in sql:
                self._rows = [("src-1", "GreetingController.java", 15, 18, SHA_1, "greeting()", "INITIAL_HIT")]
            elif "COALESCE(MAX(display_order)" in sql:
                self._rows = [(0,)]
            elif "FROM interview_cards" in sql:
                self._rows = [("card-1", "rev-3-0", "REST API", "Q?", "P", "intent_match", ["src-1"], None, False, False)]
            elif "INSERT INTO interview_cards" in sql:
                self._rows = [("card-2",)]
            else:
                self._rows = []

        def fetchall(self):
            return list(self._rows)

        def fetchone(self):
            return self._rows[0] if self._rows else None

    def fake_llm(prompt, schema, remaining, validate):
        return validate(
            {
                "action": "finish",
                "cards": [
                    {
                        "skill_key": "rev-3-0",
                        "question": "Câu tiếp theo?",
                        "evidence_level": "intent_match",
                        "source_keys": ["src-1"],
                        "listening_points": ["Should be ignored for SV"],
                    }
                ],
                "feedback": {
                    "clear_points": ["Nêu đúng tham số mặc định"],
                    "code_verified": ["Dòng 15 có defaultValue='World'"],
                    "gaps": [],
                    "practice_tip": "Thử viết test cho trường hợp thiếu param.",
                    "source_keys": ["src-1", "src-999"],
                },
            }
        ), {"input_tokens": 90, "output_tokens": 30}

    outcome = agent.run_turn(
        StudentCur(),
        _scope(mode="STUDENT", practice_mode="GUIDED"),
        "turn-sv-1",
        "ANSWER",
        {"cardId": "card-1", "answer": "Mặc định là World"},
        llm_fn=fake_llm,
    )
    assert private_notes == []
    assert outcome["session_status"] == "ACTIVE"
    assert outcome["payload_json"]["result"]["feedback"]["source_keys"] == ["src-1"]


def test_execute_turn_aborts_late_commit_when_session_cancelled(monkeypatch):
    tx_state = {"rollbacks": 0, "commits": 0}

    class FakeConn:
        def __init__(self, mode):
            self.mode = mode

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            if exc_type:
                tx_state["rollbacks"] += 1
            else:
                tx_state["commits"] += 1

        def cursor(self):
            return FakeCur(self.mode)

        def rollback(self):
            tx_state["rollbacks"] += 1

    class FakeCur:
        def __init__(self, mode):
            self.mode = mode
            self._rows = []

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def execute(self, sql, params=None):
            if "SET status = 'RUNNING'" in sql:
                self._rows = [("sess-1", "EMPLOYER", "owner-1", "org-1", "FOLLOW_UP", {"note": "x"})]
            elif "SET status = 'SUCCEEDED'" in sql:
                # Simulate session cancelled/withdrawn before pre-commit guard!
                self._rows = []
            else:
                self._rows = []

        def fetchone(self):
            return self._rows[0] if self._rows else None

    @contextmanager
    def noop_hb(sql, args):
        yield

    conn_calls = 0
    def fake_connect():
        nonlocal conn_calls
        conn_calls += 1
        return FakeConn(conn_calls)

    monkeypatch.setattr(interview_tasks.postgres, "connect", fake_connect)
    monkeypatch.setattr(interview_tasks.runs, "heartbeat", noop_hb)
    monkeypatch.setattr(interview_store, "load_verified_scope", lambda *a: _scope())
    monkeypatch.setattr(
        interview_tasks.agent,
        "run_turn",
        lambda *a, **kw: {
            "session_status": "ACTIVE",
            "approved_question": "Q?",
            "payload_json": {},
            "timing_json": {},
            "token_usage": {},
        },
    )

    ok = interview_tasks.execute_turn("turn-late", 0)
    assert ok is False
    assert tx_state["rollbacks"] >= 1


def test_agent_marks_fallback_used_when_budget_stops_loop(monkeypatch):
    class MinCur:
        def __init__(self):
            self._rows = []

        def execute(self, sql, params=None):
            if "FROM interview_cards" in sql and "COALESCE(MAX(display_order)" in sql:
                self._rows = [(0,)]
            elif "INSERT INTO interview_cards" in sql:
                self._rows = [("00000000-0000-0000-0000-000000000902",)]
            else:
                self._rows = []

        def fetchall(self):
            return list(self._rows)

        def fetchone(self):
            return self._rows[0] if self._rows else None

    monkeypatch.setattr(agent.TurnBudget, "can_call_model", lambda self: (False, "TIME_BUDGET_EXCEEDED"))
    monkeypatch.setattr(agent.interview_store, "append_event", lambda *a, **kw: None)

    out = agent.run_turn(MinCur(), _scope(), "turn-timeout", "FOLLOW_UP", {"note": "test"}, llm_fn=lambda *a: None)
    assert out["payload_json"]["result"]["fallback_used"] is True


def test_ground_cards_resolves_skill_name_when_skill_key_uses_display_name():
    grounded = agent._ground_cards(
        [{"skill_key": "JWT", "question": "Giải thích Filter xác thực?", "evidence_level": "intent_match", "source_keys": ["src-1"]}],
        _scope(),
        {"rev-3-1": {"evidence_level": "intent_match", "source_keys": ["src-1"]}},
        {"src-1": {"source_key": "src-1", "file_path": "JwtFilter.java", "line_start": 10, "line_end": 20}},
        ["rev-3-1"],
        "ANSWER",
    )
    assert len(grounded) == 1
    assert grounded[0]["skill_key"] == "rev-3-1"
    assert grounded[0]["question"] == "Giải thích Filter xác thực?"


@pytest.mark.parametrize("skill,refs", [
    ("rev-3-1", ["rest"]), ("rev-3-1", ["fake"]), ("rev-3-1", []),
    ("rev-3-0", ["rest"]), ("unknown", ["jwt"]),
])
def test_no_cross_skill_or_silent_replacement(skill, refs):
    raw = dict(skill_key=skill, question="JWT?", evidence_level="intent_match", source_keys=refs)
    evidence = {"rev-3-1": dict(evidence_level="intent_match", source_keys=["jwt"])}
    assert not agent._ground_cards([raw], _scope(), evidence, {"jwt": {}, "rest": {}}, ["rev-3-1"], "ANSWER")


def test_context_only_cannot_prove_operation():
    raw = dict(skill_key="rev-3-1", question="JWT?", evidence_level="intent_match", source_keys=["ctx"])
    ev = dict(evidence_level="intent_match", source_keys=["jwt", "ctx"], context_keys=["ctx"])
    cards = agent._ground_cards([raw], _scope(), {"rev-3-1": ev}, {"ctx": {}}, ["rev-3-1"], "ANSWER")
    assert cards[0]["evidence_level"] == "technology_only"


def test_wrong_citations_do_not_verify_student_answer_or_summary():
    data = dict(code_verified=["JWT verified"], hint_text="See REST", source_keys=["rest"])
    assert not agent._sanitize_feedback(data, {"jwt"})["code_verified"]
    assert agent._sanitize_hint(data, {"jwt"}) is None
    summary = dict(headline="Review", items=[dict(skill_name="JWT", source_keys=["rest"])])
    cards = [dict(skill_name="JWT", source_keys=["jwt"])]
    assert agent._sanitize_summary(summary, {"jwt", "rest"}, cards)["items"] == []


@pytest.mark.parametrize("repair", [True, False])
def test_active_card_controls_sources_and_retry(monkeypatch, repair):
    sources = {k: dict(source_key=k, file_path=k, line_start=1, line_end=2,
                       snippet=k, origin="INITIAL_HIT") for k in ("old", "current", "unrelated")}
    cards = [dict(id=k, skill_key="rev-3-1", skill_name="JWT", question=k,
                  source_keys=[k], limitations="", evidence_level="intent_match") for k in ("old", "current")]
    monkeypatch.setattr(agent, "_load_session_sources_map", lambda *_: sources)
    monkeypatch.setattr(agent, "_load_session_cards_summary", lambda *_: cards)
    inserted = []

    class Cursor:
        def execute(self, sql, params):
            if "INSERT INTO interview_cards" in sql:
                inserted.append(params)

        def fetchone(self):
            return (1,)

    prompts = []

    def model(prompt, *_):
        prompts.append(prompt)
        data = json.loads(prompt.split("<UNTRUSTED_DATA>\n")[-1].split("\n</UNTRUSTED_DATA>")[0])
        assert [s["source_key"] for s in data["available_sources"]] == ["current"]
        valid = repair and len(prompts) == 2
        card = dict(skill_key="rev-3-1", question="correct" if valid else "invalid",
                    source_keys=["current" if valid else "old"], evidence_level="intent_match")
        return dict(action="finish", cards=[card]), {}

    out = agent.run_turn(Cursor(), _scope(), "t", "FOLLOW_UP",
                         {"cardId": "current", "skillKey": "rev-3-0"}, llm_fn=model)
    result = out["payload_json"]["result"]
    assert len(prompts) == 2 and result["citation_retry"]
    assert result["fallback_used"] is (not repair)
    assert inserted[0][7] == ["current"]
    assert out["approved_question"] != "invalid"
    if repair:
        assert out["approved_question"] == "correct"


def test_role_specific_fallback_same_source():
    sources = {"jwt": dict(file_path="JwtService.java", line_start=1, line_end=4)}
    evidence = {"rev-3-1": dict(source_keys=["jwt"], evidence_level="intent_match")}
    questions = [agent._fallback_cards(_scope(mode), ["rev-3-1"], evidence, sources, "PREPARE")[0]["question"]
                 for mode in ("STUDENT", "EMPLOYER")]
    assert questions[0] != questions[1]
    assert all("JwtService.java" in q for q in questions)


@pytest.mark.parametrize("input_mode", ["TEXT", "VOICE"])
def test_e83_three_cards_same_skill_answer_clarify_hint_and_finish(monkeypatch, input_mode):
    sources = {f"s{i}": dict(source_key=f"s{i}", file_path=f"File{i}.java", line_start=i * 10, line_end=i * 10 + 4,
                            snippet=f"code {i}", origin="INITIAL_HIT") for i in (1, 2, 3)}
    cards = [dict(id=f"c{i}", skill_key="rev-3-1", skill_name="JWT", question=f"Q{i}",
                  purpose="P", source_keys=[f"s{i}"], limitations="", evidence_level="intent_match",
                  pinned=False, skipped=False) for i in (1, 2, 3)]
    monkeypatch.setattr(agent, "_load_session_sources_map", lambda *_: sources)
    monkeypatch.setattr(agent, "_load_session_cards_summary", lambda *_: cards)

    inserted = []

    class Cur:
        def __init__(self):
            self._rows = []

        def execute(self, sql, params=None):
            if "FROM interview_turns" in sql and "answered_card_id" in sql:
                # Only c1 and c2 were actually answered; c3 is unanswered active card.
                self._rows = [("c1",), ("c2",)]
            elif "COALESCE(MAX(display_order)" in sql:
                self._rows = [(2,)]
            elif "INSERT INTO interview_cards" in sql:
                inserted.append(params)
                self._rows = [(f"new-{len(inserted)}",)]
            else:
                self._rows = []

        def fetchone(self):
            return self._rows[0] if self._rows else None

        def fetchall(self):
            return list(self._rows)

    seen_sources = []

    def answer_model(prompt, *_):
        data = json.loads(prompt.split("<UNTRUSTED_DATA>\n")[-1].split("\n</UNTRUSTED_DATA>")[0])
        seen_sources.append([s["source_key"] for s in data["available_sources"]])
        return dict(
            action="finish",
            cards=[dict(skill_key="rev-3-1", question="Q_NEXT?", source_keys=["s2"], evidence_level="intent_match")],
            feedback=dict(clear_points=["Đúng ý c2"], code_verified=["Xác minh s2"], gaps=[], practice_tip="", source_keys=["s2"]),
        ), {"input_tokens": 10, "output_tokens": 5, "attempts": 1}

    sv_scope = _scope("STUDENT", practice_mode="GUIDED")
    out_ans = agent.run_turn(Cur(), sv_scope, "t-ans", "ANSWER", {
        "cardId": "c2", "answer": "JWT HMAC", "inputMode": input_mode,
    }, llm_fn=answer_model)
    assert seen_sources[0] == ["s2"]
    assert out_ans["answered_card_id"] == "c2"
    assert out_ans["active_card_id"] == "new-1"
    assert out_ans["payload_json"]["result"]["feedback"]["answered_card_id"] == "c2"
    assert out_ans["payload_json"]["result"]["feedback"]["status"] == "READY"
    assert inserted[-1][11] is None and inserted[-1][12] == "ANSWER"

    # CLARIFY links parent_card_id = c2 and produces no feedback
    out_clar = agent.run_turn(Cur(), sv_scope, "t-clr", "CLARIFY", {"cardId": "c2"}, llm_fn=answer_model)
    assert out_clar["answered_card_id"] is None
    assert "feedback" not in out_clar["payload_json"]["result"]
    assert inserted[-1][11] == "c2" and inserted[-1][12] == "CLARIFY"

    # FINISH only passes answered cards (c1, c2) to summary, never c3
    finish_prompts = []

    def finish_model(prompt, *_):
        data = json.loads(prompt.split("<UNTRUSTED_DATA>\n")[-1].split("\n</UNTRUSTED_DATA>")[0])
        finish_prompts.append([c["id"] for c in data["existing_cards"]])
        return dict(action="finish", summary=dict(headline="OK", items=[], unverified_notes=[])), {}

    out_fin = agent.run_turn(Cur(), sv_scope, "t-fin", "FINISH", {}, llm_fn=finish_model)
    assert finish_prompts == [["c1", "c2"]]
    assert out_fin["answered_card_id"] is None and out_fin["active_card_id"] is None


def test_e84_budget_attempts_per_part_fallback_and_no_raw_answer_log(monkeypatch, caplog):
    from engine.infrastructure.gemini_agent import AgentProviderError

    sources = {"jwt": dict(source_key="jwt", file_path="Jwt.java", line_start=1, line_end=5, snippet="sign", origin="INITIAL_HIT")}
    cards = [dict(id="c1", skill_key="rev-3-1", skill_name="JWT", question="Q1", purpose="P",
                  source_keys=["jwt"], limitations="", evidence_level="intent_match", pinned=False, skipped=False)]
    monkeypatch.setattr(agent, "_load_session_sources_map", lambda *_: sources)
    monkeypatch.setattr(agent, "_load_session_cards_summary", lambda *_: cards)

    class Cur:
        def execute(self, sql, params=None):
            self._sql = sql

        def fetchone(self):
            return (0,) if "MAX(display_order)" in self._sql else ("card-fb-1",)

        def fetchall(self):
            return []

    budget = agent.TurnBudget.for_kind("ANSWER", skill_count=1)
    budget.record_model_usage({"input_tokens": 50, "output_tokens": 20, "attempts": 2})
    assert budget.model_calls == 2

    def failing_model(*_):
        raise AgentProviderError("RATE_LIMITED_429", "Gemini HTTP 429", attempts=2)

    secret_answer = "SECRET_STUDENT_ANSWER_RAW_DO_NOT_LOG"
    caplog.clear()
    out = agent.run_turn(Cur(), _scope("STUDENT", practice_mode="GUIDED"), "t-429", "ANSWER", {"cardId": "c1", "answer": secret_answer}, llm_fn=failing_model)
    res = out["payload_json"]["result"]
    assert res["question_fallback_used"] is True
    assert res["feedback_fallback_used"] is True
    assert res["feedback"]["status"] == "UNAVAILABLE"
    assert res["diagnostics"]["reason_code"] == "RATE_LIMITED_429"
    assert res["diagnostics"]["attempts"] == 2
    assert secret_answer not in caplog.text
