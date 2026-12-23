"""Bounded, server-controlled student follow-ups based on the validated review."""

from copy import deepcopy

from .response_guard import safe_reply
from .scenarios import near_duplicate


def confirmation_pending(active, frozen):
    previous = frozen.get("followup") or {}
    return bool(active.get("parent_card_id")
                and previous.get("parentId") == active["parent_card_id"]
                and previous.get("reason") == "NEEDS_CLARIFICATION"
                and previous.get("conceptId") == frozen["concepts"][0]["conceptId"]
                and len(frozen["concepts"]) == 1)


def choose_question(active, frozen, review, proposed, language):
    """Use the model's new question only when the current concept can be left."""
    items = review.get("concepts") or []
    if not items:
        return proposed, None
    priorities = {"CLARIFY": 0, "RETEST_CONCEPT": 1, "PRACTICE_CONCEPT": 2,
                  "SHIFT_CONCEPTUAL": 3, "ADVANCE_EXAMPLE": 4, "NEXT_TOPIC": 5}
    item = min(items, key=lambda x: (priorities.get(x["nextAction"], 6),
                                     x.get("reasonCode") != "NEEDS_CLARIFICATION"))
    action = item["nextAction"]
    if action in ("PRACTICE_CONCEPT", "SHIFT_CONCEPTUAL") and proposed and not near_duplicate(
            proposed[0]["question"], [active["question"]], 0.6):
        # "I don't know" deserves a new, smaller question instead of the same one again.
        item.update(nextQuestion=proposed[0]["question"])
        return proposed, None
    previous = frozen.get("followup") or {}
    if previous and (action == "CLARIFY" or previous.get("action") != "CLARIFY"):
        # A second inconclusive answer is not a new confirmation opportunity.
        item.update(nextAction="NEXT_TOPIC", nextQuestion="")
        return proposed, None
    if action == "NEXT_TOPIC":
        return proposed, None

    spec = next(c for c in frozen["concepts"] if c["conceptId"] == item["conceptId"])
    vi = language == "vi"
    title = spec["title"]
    questions = {
        "CLARIFY": (
            "Bạn có thể nói rõ kết luận và chi tiết nào giúp bạn đi đến kết luận đó không?",
            "What is your conclusion and which detail supports it?"),
        "RETEST_CONCEPT": (
            "Bạn có thể dùng một ví dụ khác để kiểm tra lại cách giải thích của mình không?",
            "How would you check your explanation using a different example?"),
        "ADVANCE_EXAMPLE": (
            "Hãy chọn một đầu vào khác và giải thích kết quả mà bạn dự đoán.",
            "Choose another input and explain your prediction."),
        "SHIFT_CONCEPTUAL": (
            "Nếu được giao phần này, bạn sẽ bắt đầu như thế nào và vì sao?",
            "How would you approach this task and why?"),
        "PRACTICE_CONCEPT": (
            "Bạn có thể mô tả bước đầu tiên mà bạn hiểu trong ví dụ này không?",
            "Which first step of the example can you explain?"),
    }
    prompt = questions[action][0 if vi else 1]
    if action == "CLARIFY" and safe_reply(item.get("nextQuestion") or "", "deep"):
        # The reviewer's neutral question names the student's own claim.
        prompt = item["nextQuestion"]
    root = previous.get("originalQuestion", active["question"])
    question = f"{root[:480]}\n{prompt}"
    item["nextQuestion"] = prompt
    card = dict(skill_key=active["skill_key"], skill_name=active["skill_name"],
                question=question, purpose=None, evidence_level=active["evidence_level"],
                source_keys=list(active["source_keys"]), limitations=active.get("limitations"),
                minutes=2)
    # Only a clarification assesses the very same question. New exercises
    # must not inherit the previous answer key.
    if action != "CLARIFY":
        return [card], {"newExercise": action, "title": title}
    child = deepcopy(frozen)
    child.pop("cardId", None)
    child.pop("answerTurnId", None)
    child["concepts"] = [deepcopy(spec)]
    child["followup"] = dict(action=action, parentId=active["id"], conceptId=spec["conceptId"],
                             reason=item.get("reasonCode"), originalQuestion=root,
                             priorExcerpt=item.get("answerEvidence", ""),
                             usedHint=item.get("support") == "GUIDED_HINT")
    return [card], child


def exercise_criteria(frozen, followup, parent_id):
    action = followup["newExercise"]
    goal = {
        "PRACTICE_CONCEPT": "Nêu một bước xử lý và mục đích của nó.",
        "SHIFT_CONCEPTUAL": "Đề xuất cách tiếp cận hợp lý và giải thích giả định.",
        "RETEST_CONCEPT": "Đưa ra ví dụ kiểm tra kết luận và giải thích kết quả.",
        "ADVANCE_EXAMPLE": "Dự đoán kết quả với đầu vào khác và giải thích.",
    }[action]
    spec = frozen["concepts"][0]
    spec.update(title=followup["title"], expectedCorePoints=[goal],
                acceptedEquivalents=[], misconceptionSignals=[], canConfirmMisconception=False,
                conceptId=spec["conceptId"] + "." + action.lower())
    frozen["followup"] = dict(action=action, parentId=parent_id)
    return frozen
