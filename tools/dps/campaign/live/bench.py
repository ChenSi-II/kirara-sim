"""Local, persistent JSON Lines client shared by both campaign runners."""
import hashlib
import json
import math
import os
import subprocess
from pathlib import Path


def stable_seed(*parts):
    data = json.dumps(parts, separators=(',', ':')).encode()
    # Go uses a 64-bit generator. Keep public seeds safely representable in JS.
    return int(hashlib.sha256(data).hexdigest()[:12], 16)


class InvalidRotation(RuntimeError):
    pass


class Bench:
    def __init__(self, binary):
        self.binary = str(Path(binary).resolve())
        self.proc = None

    def close(self):
        if self.proc:
            try:
                self.proc.stdin.close()
            except BrokenPipeError:
                pass
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
            self.proc.stdout.close()
            self.proc = None

    def start(self):
        if self.proc is None:
            env = dict(os.environ, GOMAXPROCS='1', GOMEMLIMIT='192MiB')
            self.proc = subprocess.Popen([self.binary], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         env=env, text=True, encoding='utf8')

    def abort(self):
        """Unblock a pending read. Close the pipes once the reader has returned."""
        if self.proc:
            self.proc.kill()

    def run(self, config, n, seed, goal, detail=False, *, cycles="", per_member=False, schedule=False):
        self.start()
        q = dict(config=config, n=n, seed=seed, goal=goal, detail=detail)
        if cycles:
            q["cycles"] = cycles
        if per_member:
            q["perMember"] = True
        if schedule:
            q["schedule"] = True
        self.proc.stdin.write(json.dumps(q, separators=(',', ':')) + '\n')
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError('Simulator closed its output stream')
        data = json.loads(line)
        if 'error' in data:
            raise InvalidRotation(data['error'])
        if data['n'] != n or data['mean'] <= 0 or not math.isfinite(data['mean']):
            raise RuntimeError('Incomplete or invalid simulation output')
        return data
