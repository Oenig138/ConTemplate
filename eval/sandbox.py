"""Run model-written Python in a locked-down child (see sandbox_child.py)."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from .sandbox_child import LOCKDOWN_FAILED

TIMEOUT_S = 10
_CHILD = Path(__file__).with_name("sandbox_child.py")
_BLOCK = re.compile(r"```(?:python|py)?[ \t]*\n(.*?)```", re.DOTALL)


def extract_code(answer: str, function: str) -> str | None:
    """The last code block that defines the requested function."""
    blocks = [b for b in _BLOCK.findall(answer) if f"def {function}(" in b]
    return blocks[-1] if blocks else None


def passes(code: str, checks: str) -> bool:
    """True if `checks` (plain asserts) all hold after running `code`."""
    # The marker proves the end was reached: a bare sys.exit(0) must not pass.
    marker = f"passed-{os.urandom(8).hex()}"
    script = f"{code}\n\n{checks}\nprint({marker!r})\n"
    try:
        done = subprocess.run(
            ["/usr/bin/python3", "-I", "-S", str(_CHILD)],
            input=script, capture_output=True, text=True, timeout=TIMEOUT_S,
            env={}, cwd="/", check=False,
        )
    except subprocess.TimeoutExpired:
        return False
    if done.returncode == LOCKDOWN_FAILED and "lockdown failed" in done.stderr:
        raise RuntimeError(done.stderr.strip())
    return done.returncode == 0 and marker in done.stdout
