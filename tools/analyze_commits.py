#!/usr/bin/env python3
"""Commit-level upgrade simulation.

usage: analyze_commits.py <mint_dir> <patch_stream> <out_dir>

<patch_stream> is the output of
  git log -p --no-merges --reverse --format='commit_marker %H %s' BASE..TARGET
Each commit is applied in order onto the Mint working tree (like a cherry-pick series):
  applied   applied cleanly
  fuzzy     applied with reduced context (-C1)
  already   change is already present in Mint
  conflict  could not be applied (later dependent commits may fail too)
  missing   touches a file that does not exist in Mint
The working tree is modified; run it on a throwaway checkout.
"""
import collections, csv, os, re, subprocess, sys

mint, stream, out = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(out, exist_ok=True)
data = open(stream, "rb").read()
chunks = re.split(rb"(?m)^commit_marker ([0-9a-f]{40}) ?(.*)$", data)
# chunks: [pre, sha, subject, body, sha, subject, body, ...]


def git(*args, data=None):
    return subprocess.run(["git", "-C", mint, *args], input=data, capture_output=True)


stats = collections.Counter()
rows = []
area_conf = collections.Counter()
for i in range(1, len(chunks) - 2, 3):
    sha, subj, body = chunks[i].decode(), chunks[i + 1].decode(errors="replace"), chunks[i + 2]
    if b"diff --git " not in body:
        continue
    patch = body[body.index(b"diff --git "):]
    files = [m.decode(errors="replace") for m in re.findall(rb"(?m)^diff --git a/.*? b/(.*)$", patch)]
    if b"GIT binary patch" in patch:
        patch = re.sub(rb"(?s)diff --git [^\n]*\nnew file mode[^\n]*\nindex[^\n]*\nGIT binary patch.*?(?=\ndiff --git |\Z)", b"", patch)
    r = git("apply", "--whitespace=nowarn", "-", data=patch)
    err0 = r.stderr.decode(errors="replace")
    if r.returncode == 0:
        st = "applied"
    elif git("apply", "--check", "-R", "--whitespace=nowarn", "-", data=patch).returncode == 0:
        st = "already"
    elif git("apply", "-C1", "--whitespace=nowarn", "-", data=patch).returncode == 0:
        st = "fuzzy"
    elif "No such file" in err0 or "does not exist in index" in err0:
        st = "missing"
    else:
        st = "conflict"
        for f in files:
            segs = f.split("/")
            area_conf["/".join(segs[:2]) if len(segs) > 2 else segs[0]] += 1
    stats[st] += 1
    rows.append((sha, st, subj, ";".join(files[:6])))

with open(os.path.join(out, "commits.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["sha", "status", "subject", "files"])
    w.writerows(rows)

total = sum(stats.values())
lines = ["## Commit-level simulation", "", "| status | commits |", "|---|---|"]
for k in ("applied", "fuzzy", "already", "missing", "conflict"):
    lines.append("| %s | %d |" % (k, stats.get(k, 0)))
lines.append("| **total** | **%d** |" % total)
if total:
    lines += ["", "Conflict rate: **%.1f%%**" % (100.0 * stats.get("conflict", 0) / total), ""]
lines += ["**Top conflicting areas**", "", "| area | commits |", "|---|---|"]
for a, c in area_conf.most_common(25):
    lines.append("| `%s` | %d |" % (a, c))
lines += ["", "<details><summary>First 300 conflicting commits</summary>", "", "```"]
lines += ["%s %s" % (s[:12], sub) for s, st, sub, fl in rows if st == "conflict"][:300]
lines += ["```", "</details>"]
open(os.path.join(out, "commit_report.md"), "w").write("\n".join(lines))
print("\n".join(lines[:12]))
