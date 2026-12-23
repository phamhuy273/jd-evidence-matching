"""Read-only retrieval replay. Pass unique session ID prefixes, never raw answers."""
import argparse
from collections import Counter
import re

from engine.infrastructure import postgres
from . import experience as bank, native


def control(cur,sid,skills,sources,*,average):
    """Compare the same bank with no operation gate. No results go to Live."""
    candidates = {}
    for skill in skills:
        tag = bank.tag_for(skill["name"])
        keys = bank.references(skill,sources)
        if not tag or not keys:
            continue
        for group in ([keys] if average else [[key] for key in keys]):
            cur.execute("""
                WITH focus AS (
                    SELECT avg(c.embedding) AS v FROM interview_sources s
                    JOIN code_chunks c ON c.id=s.chunk_id AND c.repo_id=s.repo_id
                    WHERE s.session_id=%s AND s.source_key=ANY(%s)
                )
                SELECT pattern_id,stack,operation,1-(embedding <=> v) score
                FROM evi_examples,focus
                WHERE approved AND skill_tag=%s AND stack IN (%s,'agnostic')
                  AND (reviewed_by_lead OR quality_score BETWEEN 4 AND 5)
                  AND 1-(embedding <=> v) BETWEEN 0.70 AND 1.0
                ORDER BY score DESC,pattern_id
            """,(sid,group,tag,bank.stack_of(group,sources)))
            for pattern,stack,op,score in cur.fetchall():
                question = bank.question_for(tag,stack,op,pattern)
                if question and (question not in candidates or score>candidates[question][0]):
                    candidates[question] = (score,skill["name"],group,op)
    return [dict(skill=skill,keys=group,operation=op,question=q)
            for q,(_,skill,group,op) in sorted(candidates.items(),key=lambda t:-t[1][0])[:2]]


def compare(cur,sid,skills,sources):
    variants = {
        "mean": control(cur,sid,skills,sources,average=True),
        "anchor": control(cur,sid,skills,sources,average=False),
        "filtered": bank.retrieve(cur,sid,skills,sources),
    }
    for results in variants.values():
        for hit in results:
            keys = hit["keys"] if "keys" in hit else [hit["source_key"]]
            hit["target"] = {bank.operation_for(sources[k]) for k in keys}
    return variants


def replay(prefixes):
    if len(set(prefixes))!=len(prefixes) or not all(re.fullmatch("[a-f0-9]{8,32}",p) for p in prefixes):
        raise ValueError("Expected unique lowercase hex prefixes, without hyphens")
    counts = Counter()
    selected = set()
    with postgres.connect() as db,db.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")
        for i,prefix in enumerate(prefixes,1):
            cur.execute("""SELECT id,owner_user_id FROM interview_sessions
                WHERE deleted_at IS NULL AND mode='STUDENT' AND practice_mode='MOCK'
                AND status IN ('ACTIVE','COMPLETED','READY','PARTIAL')
                AND replace(id::text,'-','') LIKE %s LIMIT 2""",(prefix+"%",))
            (sid,owner), = cur.fetchall()
            scope = native.load_verified_scope(cur,str(sid),"STUDENT",str(owner),None)
            if not scope or sid in selected:
                raise ValueError("Ineligible or repeated session")
            selected.add(sid)
            info,sources = native.context(cur,scope,include_examples=False)
            skills = native.deep_skills(info["skills"])
            counts["skills"] += len(skills)
            for name,hits in compare(cur,sid,skills,sources).items():
                counts[name,"sessions"] += bool(hits)
                counts[name,"skills"] += len({hit["skill"] for hit in hits})
                counts[name,"hits"] += len(hits)
                counts[name,"op_mismatch"] += sum(h["operation"] not in h["target"] for h in hits)
                print(i,name,[(sorted(h["target"]),h["operation"]) for h in hits])
    print(len(prefixes),dict(counts))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefixes",nargs="+")
    replay(parser.parse_args().prefixes)
