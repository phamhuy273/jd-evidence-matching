"""Select executable evidence within one skill, after snapshot verification."""
import logging
import re
from .response_guard import fallback, safe_reply, grounded
from .scenarios import gap_question, is_situational, near_duplicate
from .learning_planner import concept_for, review_question


log = logging.getLogger(__name__)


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


def _grounding_key(card, choices, sources, used, context=()):
    """The verified source that a model question really talks about, or None when the question must be replaced."""
    question = card["question"]
    if not safe_reply(question, "deep") or near_duplicate(question, used):
        return None
    for key in card["source_keys"]:
        # Code reached through a tool may support a question only at the lower evidence level.
        if key in context and card.get("evidence_level") != "technology_only":
            continue
        row = sources.get(key)
        if (row and (key in choices or is_situational(question))
                and grounded(question, dict(phase="deep", source_keys=[key]),
                             {key: dict(file=row["file_path"], code=row["snippet"])})):
            return key
    return None


def _keeps_gap(card, english, used):
    question = card["question"]
    return (not english and safe_reply(question, "gap") and is_situational(question)
            and grounded(question, dict(phase="gap", skill=card["skill_name"]), {})
            and not near_duplicate(question, used))


def prepare_cards(cards, evidence, sources, english, asked=()):
    used = list(asked)
    for card in cards:
        ev = evidence[card["skill_key"]]
        primary = [k for k in ev["source_keys"] if k not in ev.get("context_keys", [])]
        choices = strong_keys(primary, sources)
        # Independent live rotation pool. A typed card still cites just its own snippet.
        review = ev.get("review")
        if review and review["source_key"] in choices:
            key = review["source_key"]
            choices.remove(key)
            choices.insert(0,key)
            fits = concept_for(card["skill_name"], review["concept_id"], card["question"])
            if fits and key in card.get("source_keys", []) and _grounding_key(
                    dict(card, source_keys=[key]), choices, sources, used):
                card["source_keys"] = [key]
            else:
                # Keep question and citation together. Never reuse a question for the wrong method.
                card.update(source_keys=[key], question=review_question(review,sources[key],english,used),
                            raw_criteria=None, purpose=None, limitations=None, evidence_level=ev["evidence_level"])
        card["practice_keys"] = choices[:4]
        if (key := _grounding_key(card, choices, sources, used, ev.get("context_keys", ()))) and not (review and review["source_key"] == key):
            card["source_keys"] = [key]
            if strong_keys([key], sources):
                card["practice_keys"] = [key, *(k for k in choices if k != key)][:4]
            used.append(card["question"])
            continue
        cited = strong_keys(card["source_keys"], sources)
        if (len(card["source_keys"]) == 1 and cited and cited[0] in choices
                and safe_reply(card["question"], "deep")
                and grounded(card["question"],dict(phase="deep",source_keys=cited),
                             {cited[0]:dict(file=sources[cited[0]]["file_path"],code=sources[cited[0]]["snippet"])})):
            card["source_keys"] = [cited[0]]
            if review and review["source_key"] == cited[0]:
                card["review_concept"] = review["concept_id"]
                card["purpose"] = "Review the previous topic" if english else review["reason"]
                if review["repeated"]:
                    card["purpose"] += " · new scenario on previous code" if english else " · luyện lại trên ví dụ cũ"
            used.append(card["question"])
            continue
        log.info("Practice card replaced: skill=%s cited=%s strong=%s safe=%s question=%s", card["skill_name"],
                 card["source_keys"], choices, bool(safe_reply(card["question"], "deep")), card["question"][:300])
        # Replace the whole question, never move an existing citation to unrelated text.
        card.update(raw_criteria=None, purpose=None, limitations=None)
        if choices:
            key = choices[0]
            name = sources[key]["file_path"].split("/")[-1]
            src = dict(file=sources[key]["file_path"], code=sources[key]["snippet"])
            card.update(source_keys=[key], evidence_level=ev["evidence_level"],
                        question=fallback(f'deep {card["skill_name"]} · luồng xử lý nghiệp vụ dựa trên {key} ({name}).',
                                          english, src=src, used_questions=used))
        elif not card["source_keys"] and _keeps_gap(card, english, used):
            card["evidence_level"] = "none"
        else:
            card.update(source_keys=[], evidence_level="none", question=gap_question(card["skill_name"], english))
        used.append(card["question"])
