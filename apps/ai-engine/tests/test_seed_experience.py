from unittest.mock import MagicMock

import pytest

from engine.application.interview import seed_experience as seed


def test_fixed_public_projects_and_compatible_patterns():
    for case in seed.CASES:
        assert seed.bank.compatible(case.tag,case.pattern)
        assert len(case.project[1]) == 40
        assert case.scenario.count("?") == 1


def test_requires_independent_complete_review():
    checks = dict.fromkeys(seed.CHECKS,True)
    assert seed.passes(dict(checks,depth=False))
    assert not seed.passes(dict(checks,grounded=False))
    assert not seed.passes(dict(checks,correct=False))
    assert not seed.passes(dict(checks,single_focus=False))
    assert not seed.passes(dict(checks,depth=False,discriminating=False))
    assert not seed.passes(dict(checks,depth=1))
    for ids in ([0,0], [0], [0,2], [False,1]):
        with pytest.raises(ValueError):
            seed.parse_reviews({"reviews":[dict(checks,id=i) for i in ids]},2)
    assert seed.parse_reviews({"reviews":[dict(checks,id=1,depth=False),dict(checks,id=0)]},2)[0]==checks


def test_no_raw_snippet_or_synthetic_transcript_published():
    cur = MagicMock()
    example = seed.CASES[0]
    checks = dict.fromkeys(seed.CHECKS,True)
    seed.insert(cur,example,"public-link","java-spring",checks,"model","fingerprint",[1.0])
    sql,args = cur.execute.call_args.args
    assert "DO NOTHING" in sql and "evi_example_seed_audit" in sql
    assert "interview_sessions" not in sql and "evi_dialogue" not in sql
    assert example.scenario not in args and seed.bank.PATTERNS[example.pattern] in args
    with pytest.raises(ValueError):
        seed.insert(cur,example,"public-link","java-spring",dict(checks,grounded=False),"model","fp",[1])
    cur.execute.assert_called_once()
