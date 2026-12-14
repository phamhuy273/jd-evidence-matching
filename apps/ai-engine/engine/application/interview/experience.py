"""Reusable questions. Only catalog text, never model prose or candidate code, crosses sessions."""
import logging
import re

import psycopg
import requests

from engine.infrastructure import ollama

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
            r"org\.springframework\.|@(?:SpringBootApplication|RestController|Service|(?:Get|Post|Put|Delete|Patch|Request)Mapping)\b",code):
        return "java-spring"
    if path.endswith((".ts",".js",".mjs",".cjs")):
        nest = bool(re.search(r"@nestjs/|@Controller\s*\(|@Injectable\s*\(",code))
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


def retrieve(cur,sid,skills,sources):
    best = {}
    for skill in skills:
        tag = tag_for(skill["name"])
        keys = references(skill,sources)
        if not tag or not keys:
            continue
        stack = stack_of(keys,sources)
        # The source keys come exclusively from the session's pinned snapshot.
        cur.execute("""
            WITH eligible AS MATERIALIZED (
                SELECT pattern_id,embedding FROM evi_examples
                WHERE approved AND skill_tag=%s AND stack IN (%s,'agnostic')
                  AND (reviewed_by_lead OR quality_score BETWEEN 4 AND 5)
            ), focus AS (
                SELECT avg(c.embedding) AS v FROM interview_sources s
                JOIN code_chunks c ON c.id=s.chunk_id AND c.repo_id=s.repo_id
                WHERE s.session_id=%s AND s.source_key=ANY(%s)
            ), ranked AS (
                SELECT pattern_id,1-(embedding <=> v) AS score FROM eligible,focus
                WHERE v IS NOT NULL
            )
            SELECT pattern_id,max(score) FROM ranked WHERE score BETWEEN 0.70 AND 1.0
            GROUP BY pattern_id ORDER BY max(score) DESC,pattern_id LIMIT 2
        """,(tag,stack,sid,keys))
        for pattern,score in cur.fetchall():
            if compatible(tag,pattern) and (pattern not in best or score>best[pattern][0]):
                best[pattern]=(score,tag)
    return [dict(skill=TAGS[tag],question=PATTERNS[p]) for p,(_,tag) in
            sorted(best.items(),key=lambda row:-row[1][0])[:2]]


def publish(cur,tag,stack,pattern,*,lead=False,score=None):
    if stack not in STACKS or not compatible(tag,pattern):
        raise ValueError("Unknown or incompatible experience")
    if not lead and (type(score) is not int or not 4<=score<=5):
        raise ValueError("Review required")
    question=PATTERNS[pattern]
    # Bound optional work on FINISH. Never send transcript, identifiers or raw snippets.
    response=requests.post(ollama._base_url()+"/api/embed",
        json={**ollama.EMBED_PARAMS,"input":[TAGS[tag]+" "+question]},timeout=(2,60 if lead else 12))
    response.raise_for_status()
    vector=response.json()["embeddings"][0]
    cur.execute("""INSERT INTO evi_examples(skill,skill_tag,stack,pattern_id,question,embedding,
                    approved,reviewed_by_lead,quality_score)
        VALUES (%s,%s,%s,%s,%s,%s::vector,true,%s,%s)
        ON CONFLICT(skill_tag,stack,pattern_id) DO UPDATE SET
            approved=true, reviewed_by_lead=evi_examples.reviewed_by_lead OR excluded.reviewed_by_lead,
            quality_score=greatest(evi_examples.quality_score,excluded.quality_score),
            question=excluded.question, embedding=excluded.embedding
        WHERE evi_examples.approved OR excluded.reviewed_by_lead""",
        (TAGS[tag],tag,stack,pattern,question,str(vector),lead,score))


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
            publish(cur,tag,stack_for(sources[key]),pattern,score=score)
    except (psycopg.Error,requests.RequestException,ValueError,KeyError,TypeError,IndexError) as exc:
        log.warning("Skipped optional experience publication (%s)",type(exc).__name__)
