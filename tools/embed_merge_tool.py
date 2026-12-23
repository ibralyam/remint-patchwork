#!/usr/bin/env python3
"""Copy tools/merge_upstream.py into the heredoc of .github/workflows/upgrade-merge.yml and the root copy.

usage: embed_merge_tool.py [repo_root]
Run it after every edit of tools/merge_upstream.py (tests/test_workflows.py fails when they differ).
"""
import os, re, sys

root = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tool = open(os.path.join(root, "tools", "merge_upstream.py")).read().rstrip("\n")
body = "\n".join((" " * 10 + l if l else "") for l in tool.split("\n"))
for rel in (".github/workflows/upgrade-merge.yml", "upgrade-merge.yml"):
    path = os.path.join(root, rel)
    text = open(path).read()
    m = re.search(r"(<<'PYEOF1'\n)(.*?)(\n *PYEOF1\n)", text, re.S)
    if not m:
        sys.exit("no PYEOF1 heredoc in " + rel)
    open(path, "w").write(text[:m.start(2)] + body + text[m.end(2):])
    print("updated", rel)
