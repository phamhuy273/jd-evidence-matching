"""Cross-session student memory. No raw answers, old code or free-text prompts."""
from collections import defaultdict
from datetime import datetime, timezone
from copy import deepcopy
import logging
import os

import psycopg

from .learning_planner import CATALOG_VERSION, TOPICS, concept_for, priority, plan, due_in, fingerprint
from .experience_operations import operation_for
from .rubric import LEVEL_LABELS

LOG = logging.getLogger(__name__)
LABELS = {label: level for level, label in LEVEL_LABELS.items() if level != "INSUFFICIENT"}


def enabled(feature):
    return os.getenv("EVI_LEARNING_" + feature, "true").lower() in {"true","1","on","yes"}


def skill_id(name):
    # JD skill keys contain a revision and ordinal, not a stable cross-JD identity.
    return name.strip().lower()


def _read(cur, scope, names):
    ids = {skill_id(n): n for n in names}
    cur.execute("""
        WITH eligible AS (
            SELECT id, updated_at FROM interview_sessions
            WHERE owner_user_id=%s AND mode='STUDENT' AND status='COMPLETED'
              AND deleted_at IS NULL AND id IS DISTINCT FROM %s::uuid
              AND NOT EXISTS (SELECT 1 FROM evi_learning_preferences p
                              WHERE p.owner_user_id=interview_sessions.owner_user_id AND NOT p.enabled)
        ), records AS (
            SELECT o.skill_id, o.concept_id, o.level, o.needs_independent_retry, o.transferred,
                   o.assessed_at, o.source_fingerprints, o.operation, s.id
            FROM eligible s JOIN evi_learning_observations o ON o.session_id=s.id
            WHERE o.excluded_at IS NULL AND o.skill_id=ANY(%s)
            UNION ALL
            SELECT lower(btrim(m.skill)),'',m.status,false,false,s.updated_at,'{}','unknown',s.id
            FROM eligible s JOIN interview_memory m ON m.session_id=s.id
            WHERE lower(btrim(m.skill))=ANY(%s) AND NOT EXISTS (
                SELECT 1 FROM evi_learning_observations o WHERE o.session_id=s.id AND o.skill_id=lower(btrim(m.skill)))
        )
        SELECT DISTINCT ON (skill_id,concept_id) skill_id,level,concept_id,needs_independent_retry,
               transferred,assessed_at,source_fingerprints,operation
        FROM records ORDER BY skill_id,concept_id,assessed_at DESC,id DESC
    """, (scope.owner_user_id, getattr(scope,"session_id",None),list(ids),list(ids)))
    groups = defaultdict(dict)
    for name, label, *fields in cur.fetchall():
        level = LABELS.get(label, label)
        if level not in LABELS.values():
            continue
        row = dict(zip(("concept_id","needs_independent_retry","transferred","assessed_at",
                        "source_fingerprints","operation"), fields))
        row.setdefault("assessed_at",datetime.now(timezone.utc))
        row["level"] = level
        groups[ids[skill_id(name)]][row.get("concept_id","")] = row
    return groups


def _load(cur, scope, names):
    if not names or getattr(scope,"mode","STUDENT") != "STUDENT" or not enabled("READ"):
        return {}
    try:
        with cur.connection.transaction():
            return _read(cur,scope,list(names))
    except psycopg.Error as error:
        LOG.warning("Learning history unavailable (%s)",type(error).__name__)
        return {}


def history(cur, scope, names):
    result = {}
    for name, group in _load(cur,scope,names).items():
        # A broad or legacy verdict cannot settle an identified concept.
        specific = [row for cid,row in group.items() if cid]
        result[name] = min(specific or group.values(),key=priority)
    return result


def review_plan(cur, scope, names):
    past = history(cur,scope,names)
    return past, plan(names,past)


def observations(summary):
    """Only validated native items or sealed per-turn concept reviews are accepted."""
    typed = "concepts" in summary
    if not typed and "dialogue" not in summary:
        return []
    grouped = defaultdict(list)
    for item in summary.get("concepts" if typed else "items",[]):
        if typed:
            name = item["skillName"]
            level = item["level"]
            turn = item.get("answerTurnId")
            cid = concept_for(name,item.get("conceptId"),item.get("question",""))
            refs = item.get("sourceKeys",[])
            if item.get("reasonCode") in {"SKIPPED","UNANSWERED","TRANSCRIPT_UNCERTAIN","CONFLICTING_SIGNALS",
                                         "TECHNICAL_UNAVAILABLE","MISSING_EVIDENCE","EXPERIENCE_GAP_ONLY"}:
                continue
            if item.get("evidenceLevel") != "none" and not refs:
                continue
        else:
            name = item["skill_name"]
            level = LABELS.get(item["status_label"])
            turn = item.get("turn_ref")
            cid = item.get("concept_id","")
            refs = item.get("source_keys",[])
        if not turn or level not in LABELS.values() or item.get("support") == "UNSUPPORTED":
            continue
        support = item.get("support") or "UNKNOWN"
        retry = bool(item.get("needsIndependentRetry") or support in ("GUIDED_HINT","SELF_CORRECTED"))
        grouped[name,cid].append(dict(skill_id=name,concept_id=cid,level=level,support=support,
            needs_independent_retry=retry,evidence_kind="practice" if refs else "theory",
            source_keys=refs,turn_ref=str(turn),item=item))
    return [rows[-1] for rows in grouped.values() if len({r["level"] for r in rows}) == 1]


def _save(cur, scope, summary, *, historical_date=None):
    rows = observations(summary)
    names = {s["skillName"] for s in scope.skills_snapshot
             if not scope.selected_skill_keys or s["skillKey"] in scope.selected_skill_keys}
    rows = [r for r in rows if r["skill_id"] in names]
    if not rows:
        return
    cur.execute("""SELECT 1 FROM interview_sessions s WHERE s.id=%s AND s.owner_user_id=%s
        AND s.mode='STUDENT' AND s.deleted_at IS NULL AND NOT EXISTS
        (SELECT 1 FROM evi_learning_preferences p WHERE p.owner_user_id=s.owner_user_id AND NOT p.enabled)
        FOR UPDATE""",(scope.session_id,scope.owner_user_id))
    if not cur.fetchone():
        return
    past = _read(cur,scope,list(names)) if enabled("READ") and historical_date is None else {}
    grouped = defaultdict(list)
    for r in rows:
        item = r.pop("item")
        name,cid = r["skill_id"],r["concept_id"]
        previous = past.get(name,{}).get(cid)
        hashes,op = [],"unknown"
        if r["source_keys"]:
            cur.execute("""SELECT snippet FROM interview_sources
                           WHERE session_id=%s AND source_key=ANY(%s)""",(scope.session_id,r["source_keys"]))
            snippets = [row[0] for row in cur.fetchall()]
            if len(snippets) != len(set(r["source_keys"])):
                continue
            hashes = [fingerprint(text[:8000]) for text in snippets]
            if cid and not any(concept_for(name,cid,text) for text in snippets):
                continue
            if len(snippets)==1:
                op = operation_for({"code":snippets[0]})
        if previous:
            item.update(previous_status=LEVEL_LABELS[previous["level"]],
                        previous_date=previous["assessed_at"].date().isoformat())
        transfer = bool(cid and previous and previous["source_fingerprints"] and op != "unknown"
                        and previous["operation"] == op and not set(hashes).intersection(previous["source_fingerprints"])
                        and r["level"]=="UNDERSTOOD" and r["support"]=="INDEPENDENT"
                        and not r["needs_independent_retry"])
        r.update(historical_date=historical_date,skill_id=skill_id(name),session_id=scope.session_id,source_fingerprints=hashes,operation=op,transferred=transfer,
                 evaluator_version=("native-v1" if "dialogue" in summary else "e8.6-v1") + "/topics-" + CATALOG_VERSION)
        cur.execute("""INSERT INTO evi_learning_observations
            (session_id,skill_id,concept_id,level,support,needs_independent_retry,evidence_kind,
             source_keys,source_fingerprints,operation,transferred,turn_ref,evaluator_version,assessed_at)
            VALUES (%(session_id)s,%(skill_id)s,%(concept_id)s,%(level)s,%(support)s,%(needs_independent_retry)s,
             %(evidence_kind)s,%(source_keys)s,%(source_fingerprints)s,%(operation)s,%(transferred)s,
             %(turn_ref)s,%(evaluator_version)s,coalesce(%(historical_date)s,clock_timestamp()))
            ON CONFLICT(session_id,skill_id,concept_id) DO NOTHING""", r)
        item.update(transferred=transfer,review_in_days=due_in(r),needsIndependentRetry=r["needs_independent_retry"])
        grouped[name].append(r)
    for name,group in grouped.items():
        if len({r["level"] for r in group}) != 1:
            continue
        r = group[0]
        cur.execute("""INSERT INTO interview_memory(session_id,skill,status,topic) VALUES (%s,%s,%s,%s)
                    ON CONFLICT(session_id,skill) DO NOTHING""",
                    (scope.session_id,name,LEVEL_LABELS[r["level"]],TOPICS.get(r["concept_id"],"")))


def record_finish(cur,scope,outcome):
    if scope.mode!="STUDENT" or outcome["session_status"]!="COMPLETED" or not enabled("WRITE"):
        return
    result = outcome["payload_json"]["result"]
    try:
        summary = deepcopy(result["summary"])
        with cur.connection.transaction():
            _save(cur,scope,summary)
        result["summary"].update(summary)
    except (psycopg.Error,ValueError,KeyError,TypeError,AttributeError) as error:
        LOG.warning("Skipped learning observation (%s)",type(error).__name__)
