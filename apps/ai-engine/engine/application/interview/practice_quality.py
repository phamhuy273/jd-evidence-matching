"""Select executable evidence within one skill, after snapshot verification."""
import re
from .response_guard import safe_reply, grounded


def _is_trivial_accessor(code):
    stripped = re.sub(r"@\w+(?:\([^()]*\))?", "", code).strip()
    body = re.search(r"\)\s*\{\s*([^;{}]+;)\s*\}\s*$", stripped, flags=re.S)
    if not body:
        return False
    stmt = body.group(1).strip()
    return bool(
        re.fullmatch(r"return\s+(?:this\.)?[a-zA-Z_]\w*\s*;", stmt)
        or re.fullmatch(r"this\.[a-zA-Z_]\w*\s*=\s*[a-zA-Z_]\w*\s*;", stmt)
    )


def quality(path, code):
    if not path.lower().endswith((".java", ".kt", ".ts", ".js", ".tsx", ".jsx", ".py", ".go", ".cs", ".php", ".rb", ".rs")):
        return 0
    code = re.sub(r"/\*.*?\*/", "", code, flags=re.S)
    code = re.sub(r"(?m)^\s*(?://|#|import |package ).*$", "", code)
    if re.search(r"\bvoid\s+main\s*\([^)]*\)\s*\{\s*SpringApplication\.run\([^;]+;\s*\}", code):
        return 0
    if re.search(r"\bfun\s+main\s*\([^)]*\)\s*\{\s*runApplication\s*<[^>]+>\s*\([^)]*\)\s*\}", code):
        return 0
    if re.search(r"\bbootstrap\s*\([^)]*\)\s*\{[^}]*NestFactory\.create\([^)]*\)[^}]*\.listen\([^)]*\)\s*;?\s*\}", code, flags=re.S):
        return 0
    if not re.search(r"\b(return|throw|await|if|try|raise|yield|for|while|switch|catch)\b|\w+\.\w+\s*\(", code):
        return 0
    if re.match(r"^\s*(?:(?:private|public|protected|static|final|const|export|readonly)\s+)*(?:final|const)\b", code):
        return 0
    if not re.search(r"\b(?:def|function|fun|func)\s+|\)\s*(?:throws [^{]+)?\s*\{|=>", code):
        return 1
    if _is_trivial_accessor(code):
        return 1
    return 2 + int(bool(re.search(r"\b(?:if|throw|try|catch|await|raise|switch)\b", code))) + int(bool(re.search(r"\w+\.\w+\s*\(", code)))


def strong_keys(keys, sources):
    eligible = []
    for key in keys:
        row = sources.get(key)
        if row:
            rank = quality(row["file_path"], row["snippet"])
            if rank >= 2:
                eligible.append((rank, key))
    return [k for _,k in sorted(eligible, key=lambda x:-x[0])]


def prepare_cards(cards, evidence, sources, english):
    for card in cards:
        ev = evidence[card["skill_key"]]
        primary = [k for k in ev["source_keys"] if k not in ev.get("context_keys", [])]
        choices = strong_keys(primary, sources)
        # Independent live rotation pool. A typed card still cites just its own snippet.
        card["practice_keys"] = choices[:4]
        cited = strong_keys(card["source_keys"], sources)
        if (len(card["source_keys"]) == 1 and cited and cited[0] in choices
                and safe_reply(card["question"], "deep")
                and grounded(card["question"],dict(phase="deep",source_keys=cited),
                             {cited[0]:dict(file=sources[cited[0]]["file_path"],code=sources[cited[0]]["snippet"])})):
            card["source_keys"] = [cited[0]]
            continue
        # Replace the whole question, never move an existing citation to unrelated text.
        card.update(raw_criteria=None, purpose=None, limitations=None)
        if choices:
            key = choices[0]
            name = sources[key]["file_path"].split("/")[-1]
            first = sources[key]["line_start"]
            card.update(source_keys=[key], evidence_level=ev["evidence_level"],
                        question=(f"How does the code at line {first} in {name} process its input?" if english else
                                  f"Trong {name}, đoạn mã từ dòng {first} xử lý dữ liệu đầu vào như thế nào?"))
        else:
            name = card["skill_name"]
            card.update(source_keys=[], evidence_level="none",
                        question=(f"How would you use {name} to validate input in this project?" if english else
                                  f"Bạn sẽ dùng {name} để kiểm tra đầu vào cho một tính năng trong dự án như thế nào?"))