import csv, io, os, unittest
from helpers import Fixture, git, write, read, lines


class AnalyzeCommits(Fixture):
    def stream(self):
        r = git(self.ref, "log", "-p", "--no-merges", "--reverse", "--format=commit_marker %H %s", "base..target")
        path = os.path.join(self.tmp, "stream.patch")
        with open(path, "wb") as f:
            f.write(r.stdout)
        return path

    def test_statuses(self):
        base = lines(1, 2, 3, 4, 5, 6, 7, 8, 9, 10)
        write(self.ref, "ok.c", base)
        write(self.ref, "dup.c", base)
        write(self.ref, "clash.c", base)
        self.commit(self.ref, "base", "base")
        write(self.ref, "ok.c", base.replace("line 9", "up 9"))
        self.commit(self.ref, "apply cleanly")
        write(self.ref, "dup.c", base.replace("line 9", "up 9"))
        self.commit(self.ref, "already in mint")
        write(self.ref, "clash.c", base.replace("line 5", "up 5"))
        self.commit(self.ref, "conflicting change")
        write(self.ref, "nofile.c", "a\nb\n")
        write(self.ref, "nofile.c", "a\nb\nc\n")
        self.commit(self.ref, "touches missing file", "target")
        write(self.mint, "ok.c", base)
        write(self.mint, "dup.c", base.replace("line 9", "up 9"))
        write(self.mint, "clash.c", base.replace("line 5", "mint 5"))
        self.commit(self.mint, "mint")
        self.run_tool("analyze_commits.py", self.mint, self.stream(), self.out)
        rows = {r["subject"]: r["status"] for r in csv.DictReader(io.StringIO(read(self.out, "commits.csv")))}
        self.assertEqual(rows["apply cleanly"], "applied")
        self.assertEqual(rows["already in mint"], "already")
        self.assertEqual(rows["conflicting change"], "conflict")
        self.assertEqual(rows["touches missing file"], "applied")  # a new file is simply added
        self.assertIn("Conflict rate", read(self.out, "commit_report.md"))

    def test_empty_stream(self):
        write(self.ref, "f.c", "1\n")
        self.commit(self.ref, "base", "base")
        self.commit(self.ref, "empty", "target")
        write(self.mint, "f.c", "1\n")
        self.commit(self.mint, "mint")
        self.run_tool("analyze_commits.py", self.mint, self.stream(), self.out)
        self.assertEqual(len(read(self.out, "commits.csv").splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
