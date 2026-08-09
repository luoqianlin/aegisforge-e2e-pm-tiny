#!/usr/bin/env python3
"""End-to-end integration test for the pm_tiny daemon and pm CLI.

Starts the real foreground pm_tiny daemon with an isolated PM_TINY_HOME and
filesystem PM_TINY_SOCK_FILE, then exercises the public CLI end to end.
"""

import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time


class TestFailure(Exception):
    """Raised when a test assertion fails."""


def run_cmd(cmd, env, timeout=30):
    """Run a command and return (returncode, stdout, stderr).

    Raises TestFailure on timeout with partial output included.
    """
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, env=env
        )
        return proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as e:
        raise TestFailure(
            "Command timed out after {}s: {}\nstdout so far:\n{}\nstderr so far:\n{}".format(
                timeout, " ".join(cmd), e.stdout or "", e.stderr or ""
            )
        )


def assert_success(cmd, env, timeout=30, expected=None):
    """Run a command and assert it exits 0; optionally assert expected in stdout."""
    rc, out, err = run_cmd(cmd, env, timeout)
    if rc != 0:
        raise TestFailure(
            "Command failed with exit code {}: {}\nstdout:\n{}\nstderr:\n{}".format(
                rc, " ".join(cmd), out, err
            )
        )
    if expected is not None and expected not in out:
        raise TestFailure(
            "Expected '{}' in output of {}\nstdout:\n{}\nstderr:\n{}".format(
                expected, " ".join(cmd), out, err
            )
        )
    return out


def extract_pid_from_ls(out, name):
    """Extract the PID for a named program from `pm ls` table output.

    The tabulate table rows look like:  | 123 | worker1 | ... |
    We match the PID column followed by the name column.
    """
    pattern = r"\|\s*(\d+)\s*\|\s*" + re.escape(name) + r"\s*\|"
    match = re.search(pattern, out)
    if not match:
        raise TestFailure(
            "Could not find PID for '{}' in pm ls output:\n{}".format(name, out)
        )
    return int(match.group(1))


def wait_for_pid_in_ls(pm_bin, env, name, timeout=30):
    """Poll `pm ls` until the named program appears with a valid PID."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        out = assert_success([pm_bin, "ls"], env, timeout=10)
        try:
            return extract_pid_from_ls(out, name)
        except TestFailure:
            time.sleep(0.2)
    raise TestFailure(
        "Timed out waiting for '{}' to appear in pm ls".format(name)
    )


def wait_for_pid_absent(pm_bin, env, name, timeout=30):
    """Poll `pm ls` until the named program disappears or has PID -1."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        out = assert_success([pm_bin, "ls"], env, timeout=10)
        if name not in out:
            return
        try:
            pid = extract_pid_from_ls(out, name)
            if pid == -1:
                return
        except TestFailure:
            return
        time.sleep(0.2)
    raise TestFailure(
        "Timed out waiting for '{}' to be removed from pm ls".format(name)
    )


def wait_for_file_content(path, expected, timeout=30):
    """Poll a file until it contains the expected content."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with open(path, "r", errors="replace") as f:
                content = f.read()
            if expected in content:
                return content
        except FileNotFoundError:
            pass
        time.sleep(0.2)
    raise TestFailure(
        "Timed out waiting for '{}' in file {}".format(expected, path)
    )


def verify_proc_exe(pid, expected_exe):
    """Return True if /proc/<pid>/exe resolves to expected_exe."""
    try:
        exe = os.readlink("/proc/{}/exe".format(pid))
    except (FileNotFoundError, PermissionError, ProcessLookupError):
        return False
    return os.path.realpath(exe) == os.path.realpath(expected_exe)


def signal_and_wait(pid, expected_exe=None, timeout=10):
    """Signal a process and wait for it to exit.

    If expected_exe is given, verify /proc/<pid>/exe matches before signaling.
    """
    if expected_exe is not None:
        if not verify_proc_exe(pid, expected_exe):
            return
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.1)
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def wait_for_daemon_exit(daemon_proc, timeout=30):
    """Wait for the daemon process to exit and reap it."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if daemon_proc.poll() is not None:
            return
        time.sleep(0.1)
    raise TestFailure("Daemon did not exit within {}s".format(timeout))


def find_binaries():
    """Locate the built pm_tiny, pm, and worker executables.

    CTest runs from the build/test/automated directory. The pm_tiny and pm
    binaries are in the build root (../../), while the worker is in the
    current directory.
    """
    cwd = os.getcwd()
    # Candidate directories for pm_tiny and pm (build root).
    root_candidates = [
        cwd,
        os.path.dirname(cwd),          # build/
        os.path.dirname(os.path.dirname(cwd)),  # workspace/
    ]
    # Candidate directories for the worker.
    worker_candidates = [
        cwd,                           # build/test/automated/
        os.path.dirname(cwd),          # build/test/
        os.path.dirname(os.path.dirname(cwd)),  # build/
    ]
    for root in root_candidates:
        p1 = os.path.join(root, "pm_tiny")
        p2 = os.path.join(root, "pm")
        if not (os.path.isfile(p1) and os.path.isfile(p2)):
            continue
        for wdir in worker_candidates:
            p3 = os.path.join(wdir, "aegisforge_pm_tiny_integration_worker")
            if os.path.isfile(p3):
                return p1, p2, p3
    raise TestFailure(
        "Could not find built binaries (pm_tiny, pm, worker). "
        "cwd={}".format(cwd)
    )


def main():
    pm_tiny_bin, pm_bin, worker_bin = find_binaries()

    # Isolated temporary home and filesystem socket.
    tmp_home = tempfile.mkdtemp(prefix="pm_tiny_test_")
    sock_file = os.path.join(tmp_home, "pm_tinyd.sock")

    env = dict(os.environ)
    env["PM_TINY_HOME"] = tmp_home
    env["PM_TINY_SOCK_FILE"] = sock_file
    env["PM_TINY_UDS_ABSTRACT_NAMESPACE"] = "0"
    env["PM_TINY_LOG_FILE"] = os.path.join(tmp_home, "pm_tiny.log")
    env["PM_TINY_PROG_CFG_FILE"] = os.path.join(tmp_home, "prog.yaml")
    env["PM_TINY_APP_LOG_DIR"] = os.path.join(tmp_home, "logs")
    env["PM_TINY_APP_ENVIRON_DIR"] = os.path.join(tmp_home, "environ")

    daemon_proc = None
    daemon_pid = None
    recorded = []  # list of (pid, expected_exe)

    try:
        # Start the daemon in the foreground.
        daemon_proc = subprocess.Popen(
            [pm_tiny_bin],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        daemon_pid = daemon_proc.pid
        recorded.append((daemon_pid, pm_tiny_bin))

        # Wait for the socket file to appear.
        deadline = time.time() + 30
        while time.time() < deadline:
            if os.path.exists(sock_file):
                break
            if daemon_proc.poll() is not None:
                out, err = daemon_proc.communicate()
                raise TestFailure(
                    "Daemon exited prematurely with code {}\nstdout:\n{}\nstderr:\n{}".format(
                        daemon_proc.returncode, out, err
                    )
                )
            time.sleep(0.1)
        else:
            raise TestFailure(
                "Timed out waiting for socket file {}".format(sock_file)
            )

        # --- pm -V ---
        out = assert_success([pm_bin, "-V"], env, timeout=10)
        if "pm:" not in out or "pm_tiny:" not in out:
            raise TestFailure("pm -V output missing version info:\n{}".format(out))

        # --- pm ls / list / status (empty) ---
        for cmd in ["ls", "list", "status"]:
            out = assert_success([pm_bin, cmd], env, timeout=10)
            if "Total:0" not in out:
                raise TestFailure(
                    "pm {} expected empty list, got:\n{}".format(cmd, out)
                )

        # --- pm start worker1 ---
        assert_success(
            [pm_bin, "start", worker_bin, "--name", "worker1"],
            env, timeout=10
        )
        pid1 = wait_for_pid_in_ls(pm_bin, env, "worker1")
        recorded.append((pid1, worker_bin))

        # --- pm inspect worker1 ---
        out = assert_success([pm_bin, "inspect", "worker1"], env, timeout=10)
        if "worker1" not in out:
            raise TestFailure(
                "pm inspect worker1 output missing name:\n{}".format(out)
            )

        # --- pm log worker1 (bounded) ---
        # Wait for the daemon to capture the worker's startup output in the
        # log file, then run `pm log` with a timeout. The log command blocks
        # until the worker exits, so a timeout is expected; we check the
        # partial output for the marker.
        log_file = os.path.join(tmp_home, "logs", "worker1.log")
        wait_for_file_content(log_file, "worker ready", timeout=10)
        try:
            proc = subprocess.run(
                [pm_bin, "log", "worker1"],
                capture_output=True, text=True, timeout=10, env=env
            )
            out = proc.stdout
        except subprocess.TimeoutExpired as e:
            out = e.stdout or b""
            if isinstance(out, bytes):
                out = out.decode(errors="replace")
        if "worker ready" not in out:
            raise TestFailure(
                "pm log worker1 output missing 'worker ready':\n{}".format(out)
            )

        # --- pm stop worker1 ---
        assert_success([pm_bin, "stop", "worker1"], env, timeout=15)
        wait_for_pid_absent(pm_bin, env, "worker1")

        # --- pm start worker1 (start existing stopped entry) ---
        assert_success([pm_bin, "start", "worker1"], env, timeout=10)
        pid_restarted = wait_for_pid_in_ls(pm_bin, env, "worker1")
        recorded.append((pid_restarted, worker_bin))

        # --- pm restart worker1 (verify PID change) ---
        assert_success([pm_bin, "restart", "worker1"], env, timeout=15)
        pid_after_restart = wait_for_pid_in_ls(pm_bin, env, "worker1")
        recorded.append((pid_after_restart, worker_bin))
        if pid_after_restart == pid_restarted:
            raise TestFailure(
                "pm restart worker1 did not change PID (still {})".format(
                    pid_after_restart
                )
            )

        # --- pm save ---
        out = assert_success([pm_bin, "save"], env, timeout=10)
        if "Success" not in out:
            raise TestFailure("pm save did not report Success:\n{}".format(out))
        cfg_file = os.path.join(tmp_home, "prog.yaml")
        if not os.path.isfile(cfg_file):
            raise TestFailure("pm save did not write config file {}".format(cfg_file))
        with open(cfg_file, "r") as f:
            cfg_content = f.read()
        if "worker1" not in cfg_content:
            raise TestFailure(
                "pm save config file missing worker1:\n{}".format(cfg_content)
            )

        # --- pm delete worker1 ---
        out = assert_success([pm_bin, "delete", "worker1"], env, timeout=15)
        if "Success" not in out:
            raise TestFailure("pm delete worker1 did not report Success:\n{}".format(out))
        wait_for_pid_absent(pm_bin, env, "worker1")

        # --- pm reload ---
        out = assert_success([pm_bin, "reload"], env, timeout=15)
        if "Success" not in out:
            raise TestFailure("pm reload did not report Success:\n{}".format(out))
        # After reload, worker1 should be re-added from the saved config.
        pid_reloaded = wait_for_pid_in_ls(pm_bin, env, "worker1")
        recorded.append((pid_reloaded, worker_bin))

        # --- pm start "<worker> --pty" --name pty-log-worker --log ---
        # The --pty is an argument to the worker inside the quoted command
        # string; --log is an option of the pm CLI.
        pty_proc = subprocess.Popen(
            [pm_bin, "start", "{} --pty".format(worker_bin),
             "--name", "pty-log-worker", "--log"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )
        # Poll the pty worker's log file for the marker.
        pty_log_file = os.path.join(tmp_home, "logs", "pty-log-worker.log")
        wait_for_file_content(pty_log_file, "worker ready (pty)", timeout=15)
        # Record the pty worker PID.
        pid_pty = wait_for_pid_in_ls(pm_bin, env, "pty-log-worker")
        recorded.append((pid_pty, worker_bin))
        # Stop the pty worker so the --log session closes and pm exits.
        assert_success([pm_bin, "stop", "pty-log-worker"], env, timeout=15)
        wait_for_pid_absent(pm_bin, env, "pty-log-worker")
        # Wait for the pm start --log subprocess to exit.
        try:
            pty_out, pty_err = pty_proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            pty_proc.kill()
            pty_out, pty_err = pty_proc.communicate()
            raise TestFailure(
                "pm start --log did not exit after pty worker stopped\n"
                "stdout:\n{}\nstderr:\n{}".format(pty_out, pty_err)
            )
        if "worker ready (pty)" not in pty_out:
            raise TestFailure(
                "pm start --log output missing 'worker ready (pty)':\n{}".format(
                    pty_out
                )
            )

        # --- pm quit ---
        # Run pm quit in a subprocess. The daemon becomes a zombie until the
        # test process reaps it, so we must reap the daemon while pm quit is
        # still waiting on is_process_exists().
        quit_proc = subprocess.Popen(
            [pm_bin, "quit"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )
        # Wait for the daemon to exit and reap it.
        wait_for_daemon_exit(daemon_proc, timeout=30)
        # Now pm quit should see the daemon is gone and exit.
        try:
            quit_out, quit_err = quit_proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            quit_proc.kill()
            quit_out, quit_err = quit_proc.communicate()
            raise TestFailure(
                "pm quit did not exit after daemon was reaped\n"
                "stdout:\n{}\nstderr:\n{}".format(quit_out, quit_err)
            )
        if quit_proc.returncode != 0:
            raise TestFailure(
                "pm quit failed with exit code {}\nstdout:\n{}\nstderr:\n{}".format(
                    quit_proc.returncode, quit_out, quit_err
                )
            )
        if "Success" not in quit_out:
            raise TestFailure(
                "pm quit did not report Success:\n{}".format(quit_out)
            )

        print("ALL INTEGRATION TESTS PASSED")
        return 0

    finally:
        # Cleanup: signal recorded child processes and wait for them.
        for pid, exe in recorded:
            signal_and_wait(pid, exe)
        if daemon_proc is not None and daemon_proc.poll() is None:
            try:
                daemon_proc.terminate()
            except ProcessLookupError:
                pass
            try:
                daemon_proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                daemon_proc.kill()
                daemon_proc.wait()
        # Remove the temporary directory.
        shutil.rmtree(tmp_home, ignore_errors=True)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except TestFailure as e:
        print("TEST FAILURE: {}".format(e), file=sys.stderr)
        sys.exit(1)
