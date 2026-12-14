"""Unit tests for deterministic E8.2 role-separated question_policy module."""

from engine.application.interview.question_policy import POLICY_VERSION, resolve_question_policy


def test_student_prepare_differs_from_employer_prepare():
    sv = resolve_question_policy("STUDENT", "GUIDED", "PREPARE", available_source_count=1, evidence_level="intent_match")
    hr = resolve_question_policy("EMPLOYER", "INTERVIEW", "PREPARE", available_source_count=1, evidence_level="intent_match")

    assert sv.policy_version == POLICY_VERSION
    assert sv.question_type == "trace_data_flow_or_predict_output"
    assert hr.question_type == "design_tradeoff_and_boundary"
    assert sv.goal != hr.goal
    assert "NO_OPENING_DESIGN_TRADEOFF_IN_PREPARE" in sv.forbidden_patterns
    assert "NO_HR_PRIVATE_NOTES" in sv.forbidden_patterns
    assert "NO_STUDENT_PRACTICE_HISTORY" in hr.forbidden_patterns


def test_student_guided_vs_mock_support_bounds():
    guided = resolve_question_policy("STUDENT", "GUIDED", "ANSWER", has_note_or_answer=True)
    mock = resolve_question_policy("STUDENT", "MOCK", "ANSWER", has_note_or_answer=True)

    assert guided.allowed_support == "GUIDED_FEEDBACK_AND_HINT"
    assert mock.allowed_support == "MOCK_NO_FEEDBACK_NO_HINT"


def test_missing_evidence_rules_differ_without_blaming():
    sv = resolve_question_policy("STUDENT", "GUIDED", "PREPARE", evidence_level="none")
    hr = resolve_question_policy("EMPLOYER", "INTERVIEW", "PREPARE", evidence_level="none")

    assert sv.question_type == "conceptual_with_assumption"
    assert hr.question_type == "missing_evidence_probe"
    assert "giả định" in sv.missing_evidence_rule.lower()
    assert "module" in hr.missing_evidence_rule.lower()


def test_single_source_variation_guides_cognitive_shift():
    single = resolve_question_policy("STUDENT", "GUIDED", "ANSWER", available_source_count=1)
    multi = resolve_question_policy("STUDENT", "GUIDED", "ANSWER", available_source_count=3)

    assert single.single_source_variation != multi.single_source_variation
    assert "1 nguồn" in single.single_source_variation
