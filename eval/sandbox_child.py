"""Child side of the sandbox: drop every privilege, then run stdin as Python.

Run only via eval/sandbox.py. Uses Landlock (no files outside /usr, no writes)
and seccomp (no network, no new processes, no signals). Neither needs root, and
neither can be undone by the code that runs afterwards. Exits 90 if any step of
the lockdown fails, so nothing ever runs unprotected.
"""

import ctypes
import os
import platform
import resource
import struct
import sys

LOCKDOWN_FAILED = 90
_LANDLOCK_CREATE, _LANDLOCK_ADD, _LANDLOCK_RESTRICT = 444, 445, 446
_PR_SET_SECCOMP, _PR_SET_NO_NEW_PRIVS = 22, 38
_READ_ONLY = (1 << 0) | (1 << 2) | (1 << 3)  # execute, read file, read directory
_DENIED_SYSCALLS = (
    41, 53,             # socket, socketpair
    56, 57, 58, 435,    # clone, fork, vfork, clone3
    59, 322,            # execve, execveat
    62, 200, 234, 424,  # kill, tkill, tgkill, pidfd_send_signal
    101, 310, 311,      # ptrace, process_vm_readv, process_vm_writev
    425, 426, 427,      # io_uring
)


def _check(result: int, step: str) -> int:
    if result < 0:
        raise OSError(ctypes.get_errno(), step)
    return result


def _restrict_files(libc) -> None:
    abi = _check(libc.syscall(_LANDLOCK_CREATE, None, ctypes.c_size_t(0), 1), "landlock abi")
    if abi < 3:
        raise OSError(f"landlock ABI {abi} is too old")
    handled = (1 << 16) - 1 if abi >= 5 else (1 << 15) - 1
    attr = struct.pack("Q", handled)
    ruleset = _check(
        libc.syscall(_LANDLOCK_CREATE, attr, ctypes.c_size_t(len(attr)), 0), "landlock create"
    )
    usr = os.open("/usr", os.O_PATH | os.O_CLOEXEC)
    rule = struct.pack("=Qi", _READ_ONLY, usr)
    _check(libc.syscall(_LANDLOCK_ADD, ruleset, 1, rule, 0), "landlock rule")
    _check(libc.syscall(_LANDLOCK_RESTRICT, ruleset, 0), "landlock restrict")
    os.close(usr)
    os.close(ruleset)


def _restrict_syscalls(libc) -> None:
    if platform.machine() != "x86_64":
        raise OSError("only x86-64 is supported")
    load, jeq, jge, ret = 0x20, 0x15, 0x35, 0x06
    count = len(_DENIED_SYSCALLS)
    program = [
        (load, 0, 0, 4),                       # architecture
        (jeq, 1, 0, 0xC000003E),               # x86-64, otherwise kill
        (ret, 0, 0, 0x80000000),
        (load, 0, 0, 0),                       # syscall number
        (jge, count + 1, 0, 0x40000000),       # x32 ABI: deny
        *((jeq, count - i, 0, nr) for i, nr in enumerate(_DENIED_SYSCALLS)),
        (ret, 0, 0, 0x7FFF0000),               # allow
        (ret, 0, 0, 0x00050001),               # deny with EPERM
    ]
    code = ctypes.create_string_buffer(
        b"".join(struct.pack("HBBI", *ins) for ins in program)
    )
    fprog = struct.pack("HxxxxxxQ", len(program), ctypes.addressof(code))
    _check(libc.prctl(_PR_SET_SECCOMP, 2, fprog, 0, 0), "seccomp")


def _lock_down() -> None:
    resource.setrlimit(resource.RLIMIT_AS, (512 << 20, 512 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (8, 8))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    libc = ctypes.CDLL(None, use_errno=True)
    _check(libc.prctl(_PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0), "no_new_privs")
    _restrict_files(libc)
    _restrict_syscalls(libc)


if __name__ == "__main__":
    source = sys.stdin.read()
    try:
        _lock_down()
    except Exception as exc:  # noqa: BLE001 — any failure must block execution
        print(f"lockdown failed: {exc}", file=sys.stderr)
        sys.exit(LOCKDOWN_FAILED)
    exec(compile(source, "<answer>", "exec"), {"__name__": "answer"})  # noqa: S102 — the point of this file
