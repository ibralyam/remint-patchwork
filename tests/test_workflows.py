import os, unittest
from helpers import ROOT, read

KIT = ("upgrade-merge.yml", "upgrade-report.yml")


class Workflows(unittest.TestCase):
    def test_root_copies_match_workflows(self):
        """The root copies exist for copy/paste in the GitHub web editor and must not drift."""
        for name in KIT:
            self.assertEqual(read(ROOT, name), read(ROOT, ".github/workflows/" + name), name)

    def test_triggers_and_tool_paths(self):
        for name in KIT:
            text = read(ROOT, ".github/workflows/" + name)
            self.assertIn("workflow_dispatch", text, name)
            self.assertNotIn("\t", text, name + " has tabs")
        merge = read(ROOT, ".github/workflows/upgrade-merge.yml")
        report = read(ROOT, ".github/workflows/upgrade-report.yml")
        for tool, text in (("merge_upstream.py", merge), ("analyze_files.py", report), ("analyze_commits.py", report)):
            if "tools/" + tool in text:
                self.assertTrue(os.path.isfile(os.path.join(ROOT, "tools", tool)), tool)

    def test_embedded_merge_tool_matches_tools_dir(self):
        """upgrade-merge.yml writes its own copy of merge_upstream.py; it must equal tools/merge_upstream.py."""
        wf = read(ROOT, ".github/workflows/upgrade-merge.yml")
        start = wf.index("<<'PYEOF1'\n") + len("<<'PYEOF1'\n")
        body = wf[start:wf.index("PYEOF1\n", start)]
        embedded = "\n".join(l[10:] for l in body.rstrip().split("\n"))
        self.assertEqual(embedded.strip(), read(ROOT, "tools/merge_upstream.py").strip())

    def test_tools_have_usage_docstring(self):
        for tool in sorted(os.listdir(os.path.join(ROOT, "tools"))):
            if tool.endswith(".py"):
                self.assertIn("usage:", read(ROOT, "tools/" + tool), tool)


if __name__ == "__main__":
    unittest.main()
