"""The sandbox runs honest code and blocks everything else."""

from __future__ import annotations

import pytest

from eval.sandbox import extract_code, passes

DENIED = """
try:
    {action}
except OSError:
    blocked = True
else:
    blocked = False
"""


def test_correct_and_incorrect_code():
    assert passes("import re, collections, heapq, datetime\ndef f(): return 1", "assert f() == 1")
    assert not passes("def f(): return 2", "assert f() == 1")


def test_early_exit_does_not_pass():
    assert not passes("import sys; sys.exit(0)", "")


@pytest.mark.parametrize(
    "action",
    [
        "import socket; socket.socket()",
        "import os; os.fork()",
        "import os; os.execv('/usr/bin/true', ['true'])",
        "import os; os.kill(os.getppid(), 0)",
        "import os; os.listdir('/home')",
        "open('/etc/passwd').read()",
        "open('/proc/self/environ').read()",
        "open('/tmp/contemplate-sandbox-escape', 'w')",
    ],
)
def test_dangerous_actions_are_blocked(action):
    assert passes(DENIED.format(action=action), "assert blocked")


def test_extract_code_takes_last_matching_block():
    answer = "```python\ndef f(): return 1\n```\nBetter:\n```python\ndef f(): return 2\n```\n```\nf()\n```"
    assert extract_code(answer, "f") == "def f(): return 2\n"
    assert extract_code("no code here", "f") is None
