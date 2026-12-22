"""Run a shell command with its output in a file and a time limit, and end the whole process tree on a timeout."""

import contextlib
import os
import subprocess
import sys
import time


def windows_shell():
    """Return the absolute cmd.exe path used by subprocess, if it can be identified."""
    shell = os.environ.get("ComSpec")
    if not shell:
        system_root = os.environ.get("SystemRoot")
        if system_root:
            shell = os.path.join(system_root, "System32", "cmd.exe")
    return shell if shell and os.path.isabs(shell) else None


def kill_tree(proc):
    """End proc and everything it started. POSIX: the child leads its own session, kill the group.
    Windows: taskkill /T walks the tree."""
    if sys.platform == "win32":
        subprocess.call(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        import signal
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            proc.kill()


@contextlib.contextmanager
def terminate_as_interrupt():
    """While inside: a termination request (SIGTERM, SIGHUP, Ctrl-Break on Windows) raises KeyboardInterrupt, so the
    code that ends a started agent's or check's whole process tree on any exception runs before this process exits.
    Started agents lead their own session, so the default action (exit at once) would leave them running."""
    import signal
    import threading

    if threading.current_thread() is not threading.main_thread():
        yield
        return

    def stop(signum, frame):
        raise KeyboardInterrupt("terminated by signal %d" % signum)

    saved = []
    for name in ("SIGTERM", "SIGHUP", "SIGBREAK"):
        number = getattr(signal, name, None)
        if number is None:
            continue
        try:
            saved.append((number, signal.signal(number, stop)))
        except (OSError, ValueError):
            pass
    try:
        yield
    finally:
        for number, previous in saved:
            signal.signal(number, previous)


def run(args, use_shell, log, minutes, cwd=None, tick=None, every=60, env=None):
    """Run args (from gate.shell) with stdout and stderr to the open file log. minutes is a float, 0 or None for
    no limit. cwd is the folder it runs in, None for the working folder. tick, when given, is called with the
    seconds so far every `every` seconds while the command runs. Returns (exit code, False), or
    (None, True) when the limit ran out and the tree was killed."""
    extra = {} if sys.platform == "win32" else {"start_new_session": True}
    if use_shell and sys.platform == "win32":
        extra["executable"] = windows_shell()
    if (os.environ if env is None else env).get("SKYWRIGHTS_UNATTENDED") == "1":
        extra["stdin"] = subprocess.DEVNULL
    proc = subprocess.Popen(args, shell=use_shell, stdout=log, stderr=subprocess.STDOUT, cwd=cwd, env=env, **extra)
    started = time.monotonic()
    limit = minutes * 60 if minutes else None
    try:
        while True:
            left = None if limit is None else max(0.0, limit - (time.monotonic() - started))
            wait = left if tick is None else (every if left is None else min(every, left))
            try:
                return proc.wait(timeout=wait), False
            except subprocess.TimeoutExpired:
                if tick is None or (left is not None and wait == left):  # the limit, not a tick, ran out
                    raise
                tick(time.monotonic() - started)
    except subprocess.TimeoutExpired:
        kill_tree(proc)
        proc.wait()
        return None, True
    except BaseException:  # an interrupt or termination: the check's process tree ends with this process
        kill_tree(proc)
        proc.wait()
        raise
