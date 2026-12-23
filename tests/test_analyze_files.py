import json, unittest
from helpers import Fixture, write, read, lines


class AnalyzeFiles(Fixture):
    def test_categories(self):
        base = lines(1, 2, 3, 4, 5, 6, 7, 8, 9, 10)
        for p in ("clean.c", "already.c", "conflict.c", "gone.c"):
            write(self.ref, p, base)
        self.commit(self.ref, "base", "base")
        write(self.ref, "clean.c", base.replace("line 9", "up 9"))
        write(self.ref, "already.c", base.replace("line 9", "up 9"))
        write(self.ref, "conflict.c", base.replace("line 5", "up 5"))
        write(self.ref, "gone.c", base.replace("line 5", "up 5"))
        write(self.ref, "arch/arm64/kernel/sam.c", "x\n")
        self.commit(self.ref, "target", "target")
        write(self.mint, "clean.c", base)
        write(self.mint, "already.c", base.replace("line 9", "up 9"))
        write(self.mint, "conflict.c", base.replace("line 5", "mint 5"))
        self.commit(self.mint, "mint")
        self.run_tool("analyze_files.py", self.mint, self.ref, "base", "target", self.out)
        res = json.loads(read(self.out, "files_target.json"))
        st = res["stats"]
        self.assertEqual((st["clean"], st["already"], st["conflict"]), (2, 1, 1))  # clean includes the new file
        self.assertEqual(st["missing"], 1)  # gone.c
        self.assertEqual(res["conflicts"][0][0], "conflict.c")
        report = read(self.out, "report_target.md")
        self.assertIn("conflict.c", report)

    def test_multiple_targets_write_summary(self):
        write(self.ref, "f.c", "1\n")
        self.commit(self.ref, "base", "base")
        write(self.ref, "f.c", "2\n")
        self.commit(self.ref, "t1", "t1")
        write(self.ref, "f.c", "3\n")
        self.commit(self.ref, "t2", "t2")
        write(self.mint, "f.c", "1\n")
        self.commit(self.mint, "mint")
        self.run_tool("analyze_files.py", self.mint, self.ref, "base", "t1,t2", self.out)
        summary = json.loads(read(self.out, "summary.json"))
        self.assertEqual(sorted(summary), ["t1", "t2"])
        self.assertEqual(summary["t1"]["stats"], {"clean": 1})


if __name__ == "__main__":
    unittest.main()
