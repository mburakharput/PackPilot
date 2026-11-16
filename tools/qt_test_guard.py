"""Time-limit a pytest subprocess; preserve its exit code and live output.

Run via: python tools/qt_test_guard.py --timeout 90 -- -m pytest ...
Only the spawned test process tree is terminated on timeout. No production
thread or application cancellation code is changed.
"""
import argparse
import os
import queue
import subprocess
import sys
import threading
import time


def run(command, *, timeout):
    if timeout <= 0:
        raise ValueError("timeout must be positive")
    proc = subprocess.Popen(command, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True,
                            errors="replace", bufsize=1)
    lines = queue.Queue()
    def read_output():
        for line in proc.stdout:
            lines.put(line)
        lines.put(None)
    reader = threading.Thread(target=read_output, daemon=True)
    reader.start()
    deadline = time.monotonic() + timeout
    done_reading = False
    timed_out = False
    while True:
        try:
            line = lines.get(timeout=0.1)
            if line is None:
                done_reading = True
            else:
                print(line, end="", flush=True)
        except queue.Empty:
            pass
        if proc.poll() is not None and done_reading:
            break
        if time.monotonic() > deadline and (proc.poll() is None or not done_reading):
            timed_out = True
            print(f"\nERROR: Qt test subprocess exceeded {timeout:g}s; stopping test process tree.",
                  file=sys.stderr, flush=True)
            if proc.poll() is None:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                                   capture_output=True, check=False, timeout=10)
                if proc.poll() is None:
                    proc.kill()
            break
    if timed_out:
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        return 124
    return proc.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeout", type=float, default=90)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        parser.error("missing subprocess arguments after --")
    return run(command, timeout=args.timeout)


if __name__ == "__main__":
    sys.exit(main())
