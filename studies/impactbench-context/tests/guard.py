"""guard.py SECONDS OUTFILE cmd...: runs cmd in this cwd with stdout+stderr to OUTFILE; after SECONDS sends TERM to that one pid. Prints its exit code."""
import subprocess, sys
limit, out, cmd = float(sys.argv[1]), sys.argv[2], sys.argv[3:]
with open(out, "ab") as f:
    p = subprocess.Popen(cmd, stdout=f, stderr=f, stdin=subprocess.DEVNULL)
    try:
        print("exit", p.wait(timeout=limit))
    except subprocess.TimeoutExpired:
        p.terminate(); print("GUARD: still running after", limit, "s; sent TERM to", p.pid, "exit", p.wait())
