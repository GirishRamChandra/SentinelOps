import json

import pytest

from sentinelops.agents.decisions import ToolSelection
from sentinelops.agents.provider import ModelTimeout, OllamaProvider


def test_ollama_transport_uses_loopback_schema_and_token_metadata(monkeypatch):
    captured = {}

    class Response:
        status = 200

        def read(self, limit):
            assert limit == 1_048_577
            return json.dumps(
                {
                    "message": {"content": '{"name":"log_search","service":"cache"}'},
                    "prompt_eval_count": 20,
                    "eval_count": 10,
                }
            ).encode()

    class Connection:
        def __init__(self, host, port, timeout):
            captured["destination"] = (host, port, timeout)

        def request(self, method, path, body, headers):
            captured["request"] = (method, path, json.loads(body), headers)

        def getresponse(self):
            return Response()

        def close(self):
            captured["closed"] = True

    monkeypatch.setattr("sentinelops.agents.provider.http.client.HTTPConnection", Connection)
    provider = OllamaProvider()
    reply = provider.generate("System prompt.", "Untrusted input.", ToolSelection, 2.0)
    assert captured["destination"] == ("127.0.0.1", 11434, 2.0)
    assert captured["request"][:2] == ("POST", "/api/chat")
    data = captured["request"][2]
    assert data["format"] == ToolSelection.model_json_schema()
    assert data["options"]["num_predict"] == 640 and not data["stream"]
    assert [message["role"] for message in data["messages"]] == ["system", "user"]
    assert ToolSelection.model_validate_json(reply.content).name == "log_search"
    assert (reply.prompt_tokens, reply.output_tokens) == (20, 10)
    assert captured["closed"]


def test_ollama_transport_timeout_is_sanitized(monkeypatch):
    class Connection:
        def __init__(self, host, port, timeout):
            pass

        def request(self, *args, **kwargs):
            raise TimeoutError("discard underlying transport details")

        def close(self):
            pass

    monkeypatch.setattr("sentinelops.agents.provider.http.client.HTTPConnection", Connection)
    with pytest.raises(ModelTimeout, match="Ollama request timed out"):
        OllamaProvider().generate("system", "context", ToolSelection, 1)
