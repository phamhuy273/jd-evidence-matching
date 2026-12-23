"""Reusable questions. Only catalog text, never model prose or candidate code, crosses sessions."""
import logging
import re

import psycopg
import requests

from engine.infrastructure import ollama
from .experience_catalog import CATALOG
from .experience_operations import operation_for

log = logging.getLogger(__name__)
PATTERNS = {
    "validation": "Nếu đầu vào không hợp lệ, đoạn xử lý này ngăn dữ liệu sai đi tiếp ở đâu?",
    "failure": "Nếu thao tác chính thất bại giữa chừng, trạng thái nào cần được khôi phục?",
    "retry": "Nếu cùng một yêu cầu được gửi hai lần, bạn tránh xử lý trùng bằng cách nào?",
    "concurrency": "Nếu hai yêu cầu cập nhật cùng một dữ liệu, bạn kiểm tra xung đột thế nào?",
    "boundary": "Trường hợp biên nào có thể làm thay đổi kết quả của đoạn xử lý này?",
    "tradeoff": "Nếu tải tăng mạnh, bạn sẽ đo gì trước khi thay đổi cách triển khai này?",
    "test": "Bạn sẽ viết kiểm thử nào để phát hiện thay đổi sai hành vi của đoạn mã này?",
    "revocation": "Nếu người dùng đăng xuất trước khi token hết hạn, bạn xử lý việc thu hồi thế nào?",
    "pagination": "Nếu dữ liệu thay đổi giữa hai lần lấy trang, bạn tránh mất hoặc lặp bản ghi thế nào?",
}
# No raw JD labels as global metadata.
TAGS = {name.casefold():name for name in (
    "Java", "Spring Boot", "Spring Security", "JPA", "Hibernate", "Hibernate/JPA",
    "JWT", "REST API", "SQL", "PostgreSQL", "MySQL", "Redis", "MongoDB", "Docker",
    "Python", "FastAPI", "Node.js", "Express", "NestJS", "TypeScript", "JavaScript",
    "GraphQL", "OAuth2", "Kafka", "RabbitMQ", "Jest", "JUnit", "React")}
ALIASES = {"springboot":"spring boot","nodejs":"node.js","nest.js":"nestjs","express.js":"express"}
STACKS = ("agnostic","java-spring","node-ts","node-nest","node-express","python-fastapi")


def tag_for(name):
    key = " ".join(name.casefold().split())
    key = ALIASES.get(key,key)
    return key if key in TAGS else None


def stack_for(src):
    path, code = src["file"].lower(), src["code"]
    if path.endswith((".java",".kt")) and re.search(
            r"org\.springframework\.|@(?:SpringBootApplication|RestController|Service|Bean|Transactional|(?:Get|Post|Put|Delete|Patch|Request)Mapping)\b",code):
        return "java-spring"
    if path.endswith((".ts",".js",".mjs",".cjs")):
        nest = bool(re.search(r"@nestjs/|@(?:Controller|Injectable|Get|Post|Put|Patch|Delete)\s*\(",code))
        express = bool(re.search(r"""(?:from\s*|require\(\s*)['"]express['"]""",code))
        if nest and express:
            return "agnostic"
        if nest:
            return "node-nest"
        if express:
            return "node-express"
        if re.search(r"""['"]node:|\bprocess\.env\b""", code):
            return "node-ts"
    if path.endswith(".py") and re.search(r"\b(?:from fastapi|import fastapi|FastAPI\()",code):
        return "python-fastapi"
    return "agnostic"


def references(skill,sources):
    return [key for key in skill.get("anchors") or skill["refs"] if key in sources]


def stack_of(keys,sources):
    stacks = {stack_for(sources[k]) for k in keys}
    return stacks.pop() if len(stacks)==1 else "agnostic"


def compatible(tag,pattern):
    if pattern=="revocation":
        return tag in ("jwt","oauth2","spring security")
    if pattern=="pagination":
        return tag in ("rest api","sql","postgresql","mysql","graphql","mongodb","jpa","hibernate/jpa")
    return tag in TAGS and pattern in PATTERNS


def question_for(tag,stack,operation,pattern):
    entry = CATALOG.get(pattern)
    if entry:
        if (entry["tag"],entry["stack"],entry["operation"]) == (tag,stack,operation):
            return entry["question"]
        return None
    key = pattern.removeprefix(operation + ":")
    return PATTERNS[key] if compatible(tag,key) else None


def fits_source(question,source):
    # A DELETE on metadata does not imply deleting a file from storage.
    if "tệp" in question.lower():
        if re.search(r"metadata",source["code"],re.I):
            return False
        return bool(re.search(r"file|upload|download|storage",source["code"],re.I))
    return True


def retrieve(cur,sid,skills,sources):
    best = {}
    for skill in skills:
        tag = tag_for(skill["name"])
        keys = references(skill,sources)
        if not tag or not keys:
            continue
        stacks = [stack_for(sources[k]) for k in keys]
        operations = [operation_for(sources[k]) for k in keys]
        # Compare each anchor independently. A client and a controller must never
        # share an averaged vector or inherit each other's stack / operation.
        cur.execute("""
            WITH focus AS (
                SELECT s.source_key,c.embedding AS v,f.stack,f.op
                FROM unnest(%s::text[],%s::text[],%s::text[]) f(key,stack,op)
                JOIN interview_sources s ON s.source_key=f.key AND s.session_id=%s
                JOIN code_chunks c ON c.id=s.chunk_id AND c.repo_id=s.repo_id
                WHERE c.embedding IS NOT NULL
            ), eligible AS MATERIALIZED (
                SELECT f.source_key,f.v,e.pattern_id,e.stack,e.operation,e.embedding
                FROM focus f JOIN evi_examples e
                  ON e.stack IN (f.stack,'agnostic')
                 AND e.operation=CASE WHEN f.op='unknown' THEN 'general' ELSE f.op END
                WHERE e.approved AND e.skill_tag=%s
                  AND (e.reviewed_by_lead OR e.quality_score BETWEEN 4 AND 5)
            ), ranked AS (
                SELECT source_key,pattern_id,stack,operation,1-(embedding <=> v) AS score
                FROM eligible
            )
            SELECT source_key,pattern_id,stack,operation,score FROM ranked
            WHERE score BETWEEN 0.70 AND 1.0 ORDER BY score DESC,pattern_id,source_key
        """,(keys,stacks,operations,sid,tag))
        for key,pattern,stack,op,score in cur.fetchall():
            question = question_for(tag,stack,op,pattern)
            if question and fits_source(question,sources[key]) and (question not in best or score>best[question][0]):
                best[question] = (score,tag,key,op)
    return [dict(skill=TAGS[tag],source_key=key,operation=op,question=q)
            for q,(_,tag,key,op) in sorted(best.items(),key=lambda row:-row[1][0])[:2]]


def publish(cur,tag,stack,pattern,*,lead=False,score=None,operation="general"):
    if stack not in STACKS or not compatible(tag,pattern):
        raise ValueError("Unknown or incompatible experience")
    if not lead and (type(score) is not int or not 4<=score<=5):
        raise ValueError("Review required")
    if operation == "unknown":
        operation = "general"
    question=PATTERNS[pattern]
    # Bound optional work on FINISH. Never send transcript, identifiers or raw snippets.
    response=requests.post(ollama._base_url()+"/api/embed",
        json={**ollama.EMBED_PARAMS,"input":[TAGS[tag]+" "+question]},timeout=(2,60 if lead else 12))
    response.raise_for_status()
    vector=response.json()["embeddings"][0]
    cur.execute("""INSERT INTO evi_examples(skill,skill_tag,stack,pattern_id,question,embedding,
                    approved,reviewed_by_lead,quality_score,operation)
        VALUES (%s,%s,%s,%s,%s,%s::vector,true,%s,%s,%s)
        ON CONFLICT(skill_tag,stack,pattern_id) DO UPDATE SET
            approved=true, reviewed_by_lead=evi_examples.reviewed_by_lead OR excluded.reviewed_by_lead,
            quality_score=greatest(evi_examples.quality_score,excluded.quality_score),
            question=excluded.question, embedding=excluded.embedding
        WHERE evi_examples.approved OR excluded.reviewed_by_lead""",
        (TAGS[tag],tag,stack,operation+":"+pattern,question,str(vector),lead,score,operation))


def learn(cur,proposal,summary,skills,sources,dialogue):
    if not isinstance(proposal,dict):
        return
    name,pattern,score=map(proposal.get,("skill_name","pattern_id","score"))
    key,idx=proposal.get("source_key"),proposal.get("question_id")
    if type(idx) is not int or not 1<=idx<len(dialogue) or type(score) is not int or not 4<=score<=5:
        return
    if not all(isinstance(v,str) for v in (name,pattern,key)):
        return
    skill=next((s for s in skills if s["name"]==name),None)
    tag=tag_for(name)
    if not skill or not compatible(tag,pattern) or key not in references(skill,sources):
        return
    row=dialogue[idx-1]
    if row["role"]!="evi" or "?" not in row["text"] or sources[key]["file"].split("/")[-1].lower() not in row["text"].lower():
        return
    answer=next((r for r in dialogue[idx:] if r["role"] in ("student","evi","interrupt")),None)
    if not answer or answer["role"]!="student" or not any(
            i["skill_name"]==name and key in i["source_keys"] and answer["text"] in i.get("quotes",[])
            and i["status_label"]!="Chưa đủ dữ liệu" for i in summary["items"]):
        return
    try:
        with cur.connection.transaction():
            publish(cur,tag,stack_for(sources[key]),pattern,score=score,
                    operation=operation_for(sources[key]))
    except (psycopg.Error,requests.RequestException,ValueError,KeyError,TypeError,IndexError) as exc:
        log.warning("Skipped optional experience publication (%s)",type(exc).__name__)
