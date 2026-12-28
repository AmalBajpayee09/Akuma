import json

import pytest

from akuma.core.models import Proposal
from akuma.providers.http import Chat, generate


class Stub:
    def complete(self, request, timeout):
        assert len(request["messages"]) == 2
        return Proposal(test="def test_limit(): assert limit(500)")


def test_explicit_input():
    assert "limit" in generate(Stub(), "Check limit", 2).test
    with pytest.raises(ValueError):
        generate(Stub(), "Cookie: private", 1)


@pytest.mark.parametrize("name", ["ollama", "openai"])
def test_transport(monkeypatch, name):
    class Response:
        status = 200

        def read(self, size):
            msg = {
                "content": json.dumps({"test": "def test_limit(): assert limit(500)"})
            }
            return json.dumps({"message": msg, "choices": [{"message": msg}]}).encode()

    class Connection:
        def __init__(self, *args, **kwargs):
            pass

        def request(self, method, path, data, headers):
            assert method == "POST"
            assert ("Authorization" in headers) == (name == "openai")
            assert b"private" not in data

        def getresponse(self):
            return Response()

        def close(self):
            pass

    monkeypatch.setenv("AKUMA_CHAT_URL", "https://example.invalid/v1/chat/completions")
    monkeypatch.setenv("AKUMA_API_KEY", "private")
    monkeypatch.setattr("http.client.HTTPSConnection", Connection)
    monkeypatch.setattr("http.client.HTTPConnection", Connection)
    assert generate(Chat(name, "example"), "Check limit", 1).test.startswith("def")


def test_ollama_output(monkeypatch):
    from akuma.repair.boundary import Choice

    class Connection:
        def __init__(self, host, port, timeout):
            assert (host, port) == ("127.0.0.1", 11434)

        def request(self, method, path, data, headers):
            body = json.loads(data)
            assert "operator" in body["format"]["properties"]
            assert body["options"]["temperature"] == 0

        def getresponse(self):
            return self

        status = 200

        def read(self, size):
            return b'{"done":true,"eval_count":9,"message":{"content":"{\\"operator\\":\\">=\\"}"}}'

        def close(self):
            pass

    monkeypatch.setattr("http.client.HTTPConnection", Connection)
    client = Chat("ollama", "local")
    assert client.complete({}, 2, Choice).operator == ">="
    assert client.usage == {"eval_count": 9}
