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

    def test_tools_have_usage_docstring(self):
        for tool in sorted(os.listdir(os.path.join(ROOT, "tools"))):
            if tool.endswith(".py"):
                self.assertIn("usage:", read(ROOT, "tools/" + tool), tool)


if __name__ == "__main__":
    unittest.main()
