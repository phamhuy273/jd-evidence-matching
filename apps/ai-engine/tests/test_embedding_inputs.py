from unittest.mock import Mock

import pytest
from requests import HTTPError

from engine.infrastructure.ollama import _embed_batch


def response(status, vectors=(), message=""):
    reply = Mock(status_code=status, text=message)
    reply.json.return_value = {"embeddings": vectors}
    if status >= 400:
        reply.raise_for_status.side_effect = HTTPError(message)
    return reply


def test_long_input_keeps_both_ends_and_batch_order():
    client = Mock()
    def model(url, json, timeout):
        assert json["truncate"] is False and json["options"] == {"num_ctx": 2048}
        if any(len(text) > 4 for text in json["input"]):
            return response(400, message="the input length exceeds the context length")
        vectors = [[float("A" in t), float("B" in t)] + [0.0] * 1022 for t in json["input"]]
        return response(200, vectors)
    client.post.side_effect = model
    a, mixed, b = _embed_batch(client, "local", ["A", "AAAABBBB", "B"])
    assert a[:2] == [1, 0] and b[:2] == [0, 1]
    assert mixed[:2] == pytest.approx([2 ** -0.5] * 2)


@pytest.mark.parametrize("vector", [[0.0] * 1024, [float("nan")] * 1024, [1.0] * 32])
def test_invalid_embeddings_cannot_be_indexed(vector):
    client = Mock()
    client.post.return_value = response(200, [vector])
    with pytest.raises(ValueError, match="vector"):
        _embed_batch(client, "local", ["query"])


def test_unrelated_model_error_is_not_treated_as_a_long_input():
    client = Mock()
    client.post.return_value = response(500, message="server unavailable")
    with pytest.raises(HTTPError):
        _embed_batch(client, "local", ["query"])
    assert client.post.call_count == 1
