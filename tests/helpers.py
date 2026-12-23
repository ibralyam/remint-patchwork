import os, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")


def git(repo, *args, data=None):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    r = subprocess.run(["git", "-C", repo, *args], input=data, capture_output=True, env=env)
    if r.returncode != 0 and args[0] not in ("apply", "merge-file"):
        raise RuntimeError("git %s: %s" % (args, r.stderr.decode()))
    return r


def write(root, path, text):
    full = os.path.join(root, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "wb") as f:
        f.write(text if isinstance(text, bytes) else text.encode())


def read(root, path):
    with open(os.path.join(root, path), "rb") as f:
        return f.read().decode()


def lines(*n):
    return "".join("line %d\n" % i for i in n)


class Fixture(unittest.TestCase):
    """ref repo with tags base/target, plus a separate Mint working tree."""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = self._td.name
        self.ref = os.path.join(self.tmp, "ref")
        self.mint = os.path.join(self.tmp, "mint")
        self.out = os.path.join(self.tmp, "out")
        for d in (self.ref, self.mint):
            os.makedirs(d)
            git(d, "init", "-q")

    def tearDown(self):
        self._td.cleanup()

    def commit(self, repo, msg, tag=None):
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", msg, "--allow-empty")
        if tag:
            git(repo, "tag", tag)

    def run_tool(self, script, *args):
        r = subprocess.run([sys.executable, os.path.join(TOOLS, script), *map(str, args)], capture_output=True)
        if r.returncode != 0:
            self.fail("%s failed: %s" % (script, r.stderr.decode()))
        return r.stdout.decode()
