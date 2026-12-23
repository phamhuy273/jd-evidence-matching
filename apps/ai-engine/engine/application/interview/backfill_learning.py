"""Optional local migration of reviewed text sessions. No LLM calls or content in logs."""
import argparse
from types import SimpleNamespace

from engine.infrastructure import postgres
from .agent import _load_ordered_reviews, _load_session_cards_summary, _load_session_sources_map
from .learning_memory import _save, enabled
from .practice_summary import build_practice_summary


def backfill(cur, *, apply=False):
    if not enabled("WRITE"):
        return 0
    cur.execute("""
        SELECT s.id,s.owner_user_id,s.skills_snapshot,s.selected_skill_keys,s.updated_at
        FROM interview_sessions s
        WHERE mode='STUDENT' AND status='COMPLETED' AND deleted_at IS NULL
          AND NOT EXISTS (SELECT 1 FROM evi_learning_preferences p
                          WHERE p.owner_user_id=s.owner_user_id AND NOT p.enabled)
          AND NOT EXISTS (SELECT 1 FROM evi_learning_observations o WHERE o.session_id=s.id)
          AND NOT EXISTS (SELECT 1 FROM interview_memory m WHERE m.session_id=s.id)
          AND EXISTS (SELECT 1 FROM practice_turn_reviews r WHERE r.session_id=s.id AND review_status='READY')
        ORDER BY s.updated_at,s.id
    """)
    count = 0
    for sid,owner,skills,selected,when in cur.fetchall():
        scope = SimpleNamespace(session_id=str(sid),owner_user_id=str(owner),
                                skills_snapshot=skills,selected_skill_keys=selected)
        summary = build_practice_summary(_load_ordered_reviews(cur,str(sid)),
                                         _load_session_cards_summary(cur,str(sid)),
                                         _load_session_sources_map(cur,str(sid)))
        # Roll back the exact same writes on preview, even inside a surrounding transaction.
        with cur.connection.transaction(force_rollback=not apply):
            _save(cur,scope,summary,historical_date=when)
            cur.execute("SELECT 1 FROM evi_learning_observations WHERE session_id=%s LIMIT 1",(sid,))
            count += int(cur.fetchone() is not None)
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply",action="store_true",help="Persist eligible sessions")
    args = parser.parse_args()
    with postgres.connect() as db, db.cursor() as cursor:
        count = backfill(cursor, apply=args.apply)
    print("Saved sessions" if args.apply else "Eligible sessions (preview)", count)
