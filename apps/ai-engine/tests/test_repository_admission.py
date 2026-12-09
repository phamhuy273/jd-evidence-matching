from unittest.mock import Mock

import pytest

from engine.infrastructure import github


SHA = "a" * 40


def test_admission_pins_head_before_checking_history(monkeypatch):
    api = Mock(side_effect=[{"private": False, "fork": False}, {"sha": SHA}, [{}] * 10])
    monkeypatch.setattr(github, "_enterprise_api_get", api)
    assert github.public_snapshot("https://github.com/Owner/Repo.git/", "HEAD", strict=True) == ("owner", "repo", SHA)
    assert api.call_args_list[-1].args[0].endswith("/commits?sha=" + SHA + "&per_page=10")


@pytest.mark.parametrize("responses,ref", [
    ([{"private": True, "fork": False}], "HEAD"),
    ([{"private": False, "fork": True}], "HEAD"),
    ([{"private": False, "fork": False}, {"sha": SHA}, [{}] * 9], "HEAD"),
    ([{"private": False, "fork": False}, {"sha": SHA}], "bbbbbbb"),
    ([{"private": False, "fork": False}, {}], "HEAD"),
])
def test_ineligible_or_mismatched_snapshot_is_rejected(monkeypatch, responses, ref):
    api = Mock(side_effect=responses)
    monkeypatch.setattr(github, "_enterprise_api_get", api)
    with pytest.raises(ValueError):
        github.public_snapshot("https://github.com/owner/repo", ref, strict=True)
    assert api.call_count == len(responses)
