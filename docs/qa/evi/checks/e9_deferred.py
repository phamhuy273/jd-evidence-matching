"""60 prepared answers of E8.6h through the end-of-session review. Prints agreement per kind."""
import csv,json,os,sys,collections
from concurrent.futures import ThreadPoolExecutor
import psycopg
from engine.application.interview import deferred_review as d, assessment
rows=list(csv.DictReader(open("/checks/cases.tsv",encoding="utf8"),delimiter="\t"))
frozen={}
for l in open("/checks/results.jsonl",encoding="utf8"):
    r=json.loads(l)
    if "frozen" in r: frozen[r["id"]]=r["frozen"]
db=psycopg.connect(os.environ["DATABASE_URL"]); kinds=["correct","partial","wrong","uncertain","alternative"]; items=[]
for i,row in enumerate(rows,1):
    c=db.execute("SELECT file_path,chunk_content FROM code_chunks JOIN repositories r ON repo_id=r.id WHERE commit_hash LIKE %s AND file_path LIKE %s AND start_line=%s",(row["repo"]+"%","%/"+row["file"],int(row["start"]))).fetchall()
    c=c or [json.load(open("/out/snip.json",encoding="utf8")).get(f"Q{i:02d}")]
    if not c[0]: print("thiếu nguồn",i,row["repo"],row["file"]); continue
    for k in kinds: items.append(dict(id=f"Q{i:02d}-{k}",kind=k,question=row["question"],answer=row[k],keys=[f"src-{i}"],src={f"src-{i}":dict(file_path=c[0][0],snippet=c[0][1])},
        criteria=json.loads(json.dumps(frozen[f"Q{i:02d}"]).replace('"src-1"',f'"src-{i}"'))))
out={}; ask=[]
from engine.application.interview.rubric import is_experience_gap_only as g,is_self_reported_unknown as u
for x in items:
    if g(x["answer"]) or u(x["answer"]): out[x["id"]]=assessment.evaluate_turn_answer(x["answer"],x["criteria"],None,valid_sources=set(x["keys"]))
    else: ask.append(x)
import random; random.Random(int(sys.argv[1])).shuffle(ask); calls=0
batches=[ask[i:i+4] for i in range(0,len(ask),4)]
def go(b):
    src={k:v for x in b for k,v in x["src"].items()}
    for _ in range(3):
        try: return b,d._ask(b,src,"vi",d.generate_agent_json)
        except Exception as e: err=e
    return b,err
with ThreadPoolExecutor(3) as ex:
    for b,res in ex.map(go,batches):
        if isinstance(res,Exception): print("lỗi",res); continue
        calls+=res[1]["attempts"]
        for n,x in enumerate(b,1): out[x["id"]]=assessment.evaluate_turn_answer(x["answer"],x["criteria"],res[0].get(n),valid_sources=set(x["keys"]))
def label(r):
    if r["reviewStatus"]!="READY": return "KHÔNG CHẤM"
    c=r["concepts"][0]; return "SAI-CẦN-XEM-LẠI" if c.get("possibleContradiction") or c["level"]=="MISCONCEPTION" else c["level"]
want=dict(correct={"UNDERSTOOD"},alternative={"UNDERSTOOD"},partial={"PARTIAL"},wrong={"SAI-CẦN-XEM-LẠI"},uncertain={"INSUFFICIENT"})
tab=collections.Counter(); ok=0
for x in items:
    l=label(out[x["id"]]) if x["id"] in out else "KHÔNG CHẤM"; tab[x["kind"],l]+=1; good=l in want[x["kind"]]; ok+=good
    if not good: print("lệch",x["id"],l,"|",x["question"],"|",x["answer"],"|",(out.get(x["id"],{}).get("concepts") or [{}])[0].get("missingPart"))
print(ok,"/",len(items),"gọi model",calls,dict(tab))
json.dump({"rows":[dict(id=x["id"],kind=x["kind"],label=label(out[x["id"]]) if x["id"] in out else None) for x in items]},open(f"/out/eval60-{sys.argv[1]}.json","w"),ensure_ascii=False,indent=1)
