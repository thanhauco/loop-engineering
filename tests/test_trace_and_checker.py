"""Tests for the trace and checker layers."""

from loop_engineering.checker import CheckSuite, FunctionCheck, NoErrorCheck
from loop_engineering.trace import Trace


def _good_trace():
    t = Trace(inputs={"x": 1})
    s = t.step("work", x=1)
    s.output = 2
    s.ended_at = s.started_at
    return t.finish(result={"y": 2})


def _bad_trace():
    t = Trace(inputs={"x": 1})
    s = t.step("work", x=1)
    s.error = "boom"
    s.ended_at = s.started_at
    return t.finish(error="boom")


def test_trace_failed_flag():
    assert not _good_trace().failed
    assert _bad_trace().failed


def test_failing_step_is_first_error():
    t = Trace(inputs={})
    a = t.step("a")
    a.ended_at = a.started_at
    b = t.step("b")
    b.error = "nope"
    b.ended_at = b.started_at
    assert t.failing_step is b


def test_no_error_check():
    check = NoErrorCheck()
    assert check.check(_good_trace()).ok
    assert not check.check(_bad_trace()).ok


def test_suite_passes_and_failures():
    suite = CheckSuite()
    assert suite.passes(_good_trace())
    assert suite.failures(_bad_trace())


def test_function_check_that_raises_is_a_failure():
    def explode(_):
        raise RuntimeError("kaboom")

    suite = CheckSuite(checks=[FunctionCheck("exploding", explode)])
    failures = suite.failures(_good_trace())
    assert failures and "kaboom" in failures[0].detail


def test_suite_add_replaces_same_name():
    suite = CheckSuite()
    suite.add(FunctionCheck("dup", lambda t: True))
    suite.add(FunctionCheck("dup", lambda t: False))
    names = [c.name for c in suite.checks]
    assert names.count("dup") == 1
