"""Deterministic role-separated interview policy selection (Milestone E8.2).

Separates instructional/assessment strategy (goal, question type, support bounds,
source selection rules) from prompt prose formatting and LLM style generation.
Never touches cross-role history or scores.
"""

from dataclasses import asdict, dataclass
from typing import Any

POLICY_VERSION = "e8.7-v2"

SITUATION_RULE = (
    "Mỗi câu hỏi mới là một TÌNH HUỐNG: 1–2 câu ngắn kể một sự việc đời thường xảy ra khi hệ thống đang chạy "
    "(khách hàng, nhân viên, máy chủ, bản cập nhật, dữ liệu tăng), rồi MỘT câu hỏi đoạn mã được trích sẽ phản ứng ra sao. "
    "Có thể thêm đúng một câu ngắn hỏi sẽ sửa ở đâu. Tổng cộng không quá 55 từ, dùng từ dễ hiểu khi nghe đọc. "
    "Ví dụ giọng văn, không chép lại: 'Một nhân viên vừa nghỉ việc. Tài khoản đã khóa, nhưng token vẫn còn hạn. "
    "Với đoạn mã trong <tên tệp được trích>, người đó còn gọi được API không? Bạn sẽ sửa ở đâu?' "
    "Câu đầu tiên phải kể ai hoặc cái gì vừa gặp chuyện gì. KHÔNG mở đầu bằng 'Trong <tệp>', 'Tại <lớp>' hay tên hàm; "
    "tên tệp hoặc tên hàm chỉ xuất hiện ở câu hỏi phía sau. "
    "Sự việc phải chạm tới một điều kiện, nhánh lỗi, giá trị mặc định, truy vấn, trạng thái hoặc quyền THẬT CÓ trong snippet "
    "để trả lời được bằng chính đoạn mã đó. Không nói trước đoạn mã làm đúng hay thiếu gì, "
    "vì bạn chỉ thấy một phần kho mã. Nêu tên tệp hoặc tên hàm đúng một lần, không nêu đường dẫn hay số dòng. "
    "Mỗi thẻ dùng một sự việc khác nhau. Khi chưa có mã, kể tình huống giả định có nhắc tên kỹ năng và hỏi cách xử lý."
)


@dataclass(frozen=True)
class QuestionPolicy:
    """Immutable decision policy attached to a single turn prompt and fallback."""

    role: str
    practice_mode: str
    turn_kind: str
    goal: str
    question_type: str
    allowed_support: str
    evidence_selection_rule: str
    missing_evidence_rule: str
    single_source_variation: str
    forbidden_patterns: tuple[str, ...]
    situation_rule: str = SITUATION_RULE
    policy_version: str = POLICY_VERSION

    def to_prompt_dict(self) -> dict[str, Any]:
        return asdict(self)


def resolve_question_policy(
    mode: str,
    practice_mode: str,
    kind: str,
    *,
    available_source_count: int = 0,
    evidence_level: str = "intent_match",
    has_note_or_answer: bool = False,
) -> QuestionPolicy:
    """Return role-specific deterministic interview policy without invoking any model."""
    norm_mode = (mode or "STUDENT").strip().upper()
    norm_practice = (practice_mode or "GUIDED").strip().upper()
    norm_kind = (kind or "PREPARE").strip().upper()
    norm_level = (evidence_level or "none").strip().lower()
    single_source = int(available_source_count) <= 1

    if norm_mode == "EMPLOYER":
        goal = (
            "Lập các tình huống thực tế để ứng viên giải thích mã của mình phản ứng ra sao và sẽ sửa ở đâu."
            if norm_kind == "PREPARE"
            else (
                "Tổng hợp điểm cần trao đổi tiếp theo dựa trên các câu HR đã dùng."
                if norm_kind == "FINISH"
                else "Kiểm chứng phát biểu từ ghi chú HR bằng một tình huống cụ thể, thay đổi yêu cầu hoặc hỏi cách kiểm thử."
            )
        )
        question_type = (
            "missing_evidence_probe"
            if norm_level == "none"
            else (
                "verify_claim_and_contract_change"
                if (norm_kind == "FOLLOW_UP" and has_note_or_answer)
                else "design_tradeoff_and_boundary"
            )
        )
        single_rule = (
            "Chỉ có 1 nguồn hợp lệ: đổi góc hỏi giữa (1) thay đổi hợp đồng/annotation, "
            "(2) lỗi biên đầu vào, (3) cách kiểm thử; không chọn mã kém liên quan."
            if single_source
            else "Ưu tiên đoạn mã ở ranh giới giữa controller/service/filter hoặc nơi xử lý dữ liệu biên."
        )
        return QuestionPolicy(
            role="EMPLOYER",
            practice_mode="INTERVIEW",
            turn_kind=norm_kind,
            goal=goal,
            question_type=question_type,
            allowed_support="HR_PRIVATE_NOTES_ONLY",
            evidence_selection_rule=(
                "Chọn điểm cần xác minh, ưu tiên giao tiếp giữa các thành phần hoặc điều kiện biên."
            ),
            missing_evidence_rule=(
                "Kể một tình huống giả định cần kỹ năng đó và hỏi cách xử lý, ghi trong limitations là chưa thấy module nào trong kho đã xét, "
                "không khẳng định đã làm hoặc thiếu năng lực."
            ),
            single_source_variation=single_rule,
            forbidden_patterns=(
                "NO_PASS_FAIL_SCORE",
                "NO_COMMIT_AUTHORSHIP_GUESS",
                "NO_STUDENT_PRACTICE_HISTORY",
            ),
        )

    # STUDENT branch
    if norm_kind == "PREPARE":
        goal = "Kể một sự việc thực tế và để sinh viên lần theo đoạn mã, dự đoán điều gì sẽ xảy ra."
        qtype = "conceptual_with_assumption" if norm_level == "none" else "trace_data_flow_or_predict_output"
    elif norm_kind == "HINT":
        goal = "Gợi ý hướng tự kiểm tra dòng mã mấu chốt mà không tiết lộ đáp án."
        qtype = "guided_pointer"
    elif norm_kind == "FINISH":
        goal = "Tổng kết các ý đã trả lời trong phiên luyện hiện tại và nêu điểm cần ôn thêm."
        qtype = "evidence_bound_summary"
    else:
        goal = (
            "Làm rõ ý còn mơ hồ, đổi ví dụ tương đương khi đã hiểu chắc, hoặc nâng dần điều kiện biên."
        )
        qtype = (
            "conceptual_with_assumption"
            if norm_level == "none"
            else ("clarify_or_isomorphic_example" if has_note_or_answer else "trace_data_flow_or_predict_output")
        )

    allowed_support = "MOCK_NO_FEEDBACK_NO_HINT" if norm_practice == "MOCK" else "GUIDED_FEEDBACK_AND_HINT"
    single_rule = (
        "Chỉ có 1 nguồn hợp lệ: đổi nhiệm vụ tư duy từ dự đoán đầu ra với ví dụ mới sang giải thích rẽ nhánh "
        "hoặc hiệu ứng biên thay vì lấy đoạn mã kém liên quan."
        if single_source
        else "Chọn một ví dụ đại diện dễ theo dõi trước; chỉ đổi sang tệp/ví dụ khác sau khi đã giải thích đúng."
    )
    return QuestionPolicy(
        role="STUDENT",
        practice_mode=norm_practice,
        turn_kind=norm_kind,
        goal=goal,
        question_type=qtype,
        allowed_support=allowed_support,
        evidence_selection_rule="Ưu tiên một ví dụ đại diện dễ theo dõi trước khi mở rộng sang ví dụ khác.",
        missing_evidence_rule=(
            "Chuyển sang học khái niệm/nguyên lý với giả định rõ ràng; không kết luận sinh viên thiếu kỹ năng từ việc repo vắng mã."
        ),
        single_source_variation=single_rule,
        forbidden_patterns=(
            "NO_OPENING_DESIGN_TRADEOFF_IN_PREPARE",
            "NO_HR_PRIVATE_NOTES",
            "NO_CROSS_ROLE_HISTORY",
            "NO_PASS_FAIL_SCORE",
        ),
    )
