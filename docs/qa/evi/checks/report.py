"""Replay the Python evaluator on saved Gemini observations. No network or DB."""
import csv
import json
import random
from collections import Counter
from pathlib import Path

from engine.application.interview.assessment import evaluate_turn_answer

root = Path(__file__).parent
cases = list(csv.DictReader((root/"cases.tsv").open(encoding="utf8"), delimiter="\t"))
log = [json.loads(line) for line in (root/"results.jsonl").read_text(encoding="utf8").splitlines()]
records = {r["id"]:r for r in log}
assert len(records) == len(log)
reference = [
    ("correct","UNDERSTOOD","NEXT_TOPIC"),
    ("partial","PARTIAL","CLARIFY"),
    ("wrong","INSUFFICIENT","CLARIFY"),
    ("uncertain","INSUFFICIENT","SHIFT_CONCEPTUAL"),
    ("alternative","UNDERSTOOD","NEXT_TOPIC"),
]
details, blind = [], []
for i,case in enumerate(cases,1):
    key = f"Q{i:02d}"
    if key not in records:
        continue
    base = records[key]
    frozen = base["frozen"]
    for j,(variant,expected,action) in enumerate(reference,1):
        answer = case[variant]
        row_id = f"{key}-{j}"
        blind.append([row_id,base["url"],case["question"],answer,"","",""])
        for n in range(1,4):
            row = records.get(f"{row_id}-{n}")
            if not row:
                continue
            review = evaluate_turn_answer(answer,frozen,row["data"]["concept_observations"],
                                          valid_sources={"src-1"})
            item = next(iter(review["concepts"]),{})
            actual = item.get("level","UNAVAILABLE")
            chosen = item.get("nextAction","UNAVAILABLE")
            details.append([row_id,n,variant,expected,actual,action,chosen,
                            item.get("reasonCode"),row["usage"].get("model"),
                            actual==expected and action==chosen])

with (root/"replay.csv").open("w",encoding="utf-8-sig",newline="") as f:
    writer=csv.writer(f)
    writer.writerow(["id","run","variant","expected","observed","expected_action","action","reason","model","match"])
    writer.writerows(details)
first = [r for r in details if r[1]==1]
print("Unique",len(first),"matched",sum(r[-1] for r in first),"model",Counter(r[8] for r in first))
print("Levels",Counter(r[4] for r in first),"actions",Counter(r[6] for r in first))
print("Mismatches", [r[:7] for r in first if not r[-1]])
print("Missing", [r[0] for r in blind if r[0]+"-1" not in records])
groups = [[x for x in details if x[0]==r[0]] for r in first]
full = [g for g in groups if len(g)==3]
print("Triplicates",len(full),"consistent",sum(len({(x[4],x[6]) for x in g})==1 for g in full))
stability = root/"stability.jsonl"
if stability.exists():
    trials = [json.loads(line) for line in stability.read_text(encoding="utf8").splitlines()]
    triplets = {}
    for trial in trials:
        key, variant, num = trial["id"].split("-")
        _, target, action = reference[int(variant)-1]
        pair = trial["level"], trial["action"]
        group = triplets.setdefault(key+"-"+variant,{})
        assert num not in group and int(key[1:])%2 == 0
        group[num] = (pair,pair==(target,action))
    complete = {k:v for k,v in triplets.items() if set(v)=={"1","2","3"}}
    consistent = sum(len(set(v.values()))==1 for v in complete.values())
    print("Stability",len(trials),"calls",len(complete),"complete",consistent,"stable")
    print("Criterion agreement",sum(x[1] for v in triplets.values() for x in v.values()))
    print("Exceptions",{k:[x[0] for x in v.values()] for k,v in triplets.items() if not all(x[1] for x in v.values())})
    with (root/"stability.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id","run1","run2","run3","consistent","agreement_count"])
        for k,v in sorted(complete.items()):
            writer.writerow([k,*[" / ".join(v[str(n)][0]) for n in range(1,4)],
                             len(set(v.values()))==1,sum(x[1] for x in v.values())])
if len(blind)==60:
    random.Random(8614).shuffle(blind)
    with (root/"review-template.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.writer(f)
        writer.writerow(["Mã","Nguồn","Câu hỏi","Trả lời","Mức hiểu","Hành động","Căn cứ"])
        writer.writerows([[f"B{k:02d}",*row[1:]] for k,row in enumerate(blind,1)])
    (root/"review-key.json").write_text(json.dumps(
        {f"B{k:02d}":r[0] for k,r in enumerate(blind,1)},indent=2)+"\n",encoding="utf8")
