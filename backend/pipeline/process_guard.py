import atexit
import os
import signal
import subprocess
import threading
from typing import List, Optional, Set, Tuple

_LOCK = threading.Lock()
_ACTIVE_PIDS: Set[int] = set()
_SHUTTING_DOWN = False


def register_pid(pid: int) -> None:
    if not pid:
        return
    with _LOCK:
        _ACTIVE_PIDS.add(int(pid))


def unregister_pid(pid: int) -> None:
    if not pid:
        return
    with _LOCK:
        _ACTIVE_PIDS.discard(int(pid))


def is_shutting_down() -> bool:
    return _SHUTTING_DOWN


def kill_pid_tree(pid: int) -> None:
    if not pid:
        return
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=8,
            )
        else:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
    except Exception:
        try:
            os.kill(pid, signal.SIGTERM)
        except Exception:
            pass


def terminate_all_children() -> int:
    """Terminates all tracked child FFmpeg/FFprobe processes cleanly (called on app close)."""
    global _SHUTTING_DOWN
    _SHUTTING_DOWN = True
    with _LOCK:
        pids = list(_ACTIVE_PIDS)
        _ACTIVE_PIDS.clear()
    for pid in pids:
        kill_pid_tree(pid)
    return len(pids)


def run_tracked(
    cmd: List[str],
    timeout: Optional[int] = None,
    encoding: str = "utf-8",
    errors: str = "ignore",
) -> Tuple[int, str, str]:
    """Runs a subprocess while registering its PID so app shutdown terminates it cleanly."""
    if _SHUTTING_DOWN:
        raise RuntimeError("Application is shutting down.")

    creationflags = 0
    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding=encoding,
        errors=errors,
        creationflags=creationflags,
    )
    register_pid(proc.pid)
    try:
        out, err = proc.communicate(timeout=timeout)
        return proc.returncode, out or "", err or ""
    except subprocess.TimeoutExpired:
        kill_pid_tree(proc.pid)
        try:
            proc.communicate(timeout=3)
        except Exception:
            pass
        raise
    finally:
        unregister_pid(proc.pid)


atexit.register(terminate_all_children)
