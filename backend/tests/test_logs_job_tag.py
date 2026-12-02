from __future__ import annotations

import contextvars
import logging
from concurrent.futures import ThreadPoolExecutor

from app import logs


def _rec(msg: str) -> logging.LogRecord:
    return logging.LogRecord("app.targets.x", logging.INFO, __file__, 1, msg, None, None)


def test_job_line_gets_tag() -> None:
    token = logs.set_job("117", "rule34", "19510864")
    try:
        line = logs.format_line(_rec("hello"))
    finally:
        logs.reset_job(token)
    assert line.endswith("app.targets.x  job=117 rule34/19510864 hello")


def test_no_double_tag() -> None:
    token = logs.set_job("117", "rule34", "19510864")
    try:
        line = logs.format_line(_rec(logs.ctx() + "step=download"))
    finally:
        logs.reset_job(token)
    assert line.count("job=") == 1


def test_no_tag_outside_job() -> None:
    assert "job=" not in logs.format_line(_rec("hello"))


def test_tag_gone_after_reset() -> None:
    logs.reset_job(logs.set_job("5"))
    assert "job=" not in logs.format_line(_rec("hello"))


def test_pool_with_copied_context_keeps_tag() -> None:
    token = logs.set_job("9")
    try:
        cvc = contextvars.copy_context()
        with ThreadPoolExecutor(max_workers=1) as pool:
            line = pool.submit(cvc.run, logs.format_line, _rec("x")).result()
    finally:
        logs.reset_job(token)
    assert "job=9 x" in line
