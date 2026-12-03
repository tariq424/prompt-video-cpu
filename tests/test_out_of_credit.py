"""Owner 2026-12-03: a 402 Insufficient Balance stops the job at once; no 25 minutes of retries."""
import time

import pytest

from studio import llm


ERR = ("Error code: 402 - {'type': 'error', 'error': {'type': 'billing_error', 'message': 'Insufficient Balance "
       "(request_id: fb0)'}}")


def _llm(monkeypatch, fail):
    calls, logs, stopped = [], [], []
    monkeypatch.setattr(llm, "_dead", {})
    monkeypatch.setattr(llm, "on_out_of_credit", lambda msg: stopped.append(msg))
    monkeypatch.setattr(llm.time, "sleep", lambda s: (_ for _ in ()).throw(AssertionError("retried")))
    m = llm.LLM({"script_provider": "deepseek"}, logs.append)
    def fake(*a, **k):
        calls.append(1)
        if fail: raise RuntimeError(ERR)
        return "ok"
    monkeypatch.setattr(m, "_chat", fake)
    return m, calls, logs, stopped


def test_402_is_not_retried_and_stops_the_job(monkeypatch):
    m, calls, logs, stopped = _llm(monkeypatch, True)
    with pytest.raises(llm.OutOfCredit) as e:
        m.chat("s", "u")
    assert len(calls) == 1                                  # one call, no retry, no sleep
    assert "DeepSeek is out of credit" in str(e.value) and "Resume" in str(e.value)
    assert len(stopped) == 1 and any("OUT OF CREDIT" in l for l in logs)


def test_later_calls_fail_at_once_without_the_network(monkeypatch):
    m, calls, logs, stopped = _llm(monkeypatch, True)
    with pytest.raises(llm.OutOfCredit): m.chat("s", "u")
    for _ in range(5):
        with pytest.raises(llm.OutOfCredit): m.chat("s", "u")
    assert len(calls) == 1 and len(stopped) == 1            # callers that retry can't spin


def test_after_a_top_up_calls_work_again(monkeypatch):
    m, calls, logs, stopped = _llm(monkeypatch, False)
    llm._dead["deepseek"] = ("old", time.time() - llm.DEAD_SECS - 1)
    assert m.chat("s", "u") == "ok"


def test_other_errors_still_retry(monkeypatch):
    m, calls, logs, stopped = _llm(monkeypatch, False)
    n = {"k": 0}
    def flaky(*a, **k):
        n["k"] += 1
        if n["k"] == 1: raise RuntimeError("Error code: 529 overloaded")
        return "ok"
    monkeypatch.setattr(m, "_chat", flaky)
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    assert m.chat("s", "u") == "ok" and n["k"] == 2 and not stopped
