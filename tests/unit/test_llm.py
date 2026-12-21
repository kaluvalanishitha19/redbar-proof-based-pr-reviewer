import pytest

from redbar.llm import FakeLLM, GroqLLM, MissingAPIKey


def test_fake_llm_replays_each_agents_script_in_order():
    llm = FakeLLM({"hunter": ["one", lambda prompt: f"saw {len(prompt)} chars"]})
    assert llm.complete("hunter", "sys", "abc").text == "one"
    assert llm.complete("hunter", "sys", "abcd").text == "saw 4 chars"
    assert [call[0] for call in llm.calls] == ["hunter", "hunter"]


def test_fake_llm_fails_loudly_when_script_runs_out():
    with pytest.raises(AssertionError):
        FakeLLM({}).complete("reader", "sys", "x")


def test_groq_needs_an_api_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(MissingAPIKey):
        GroqLLM()
