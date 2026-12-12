#!/usr/bin/env python3
"""Three-way file merge of an upstream kernel range into the Mint working tree.

usage: merge_upstream.py <mint_dir> <ref_repo> <base_tag> <target_tag> <out_dir> <policy>

For every file changed between <base_tag> and <target_tag> in <ref_repo>, merge
(Mint version, base version, upstream version) with `git merge-file`.

policy (what to do with files that have real conflicts):
  keep-mint   leave the Mint file untouched, list it for manual porting   (default, builds)
  upstream    take the upstream side for conflicting hunks, except in CRITICAL paths (kept as Mint)
  markers     write the file with conflict markers (the build will fail; for manual editing)
"""
import collections, json, os, re, subprocess, sys, tempfile

mint, ref, base, target, out, policy = sys.argv[1:7]
os.makedirs(out, exist_ok=True)
CONF_DIR = os.path.join(out, "conflict_files")
os.makedirs(CONF_DIR, exist_ok=True)

CRITICAL = ("kernel/sched", "mm/", "arch/arm64", "security/", "fs/exec.c", "fs/namespace.c",
            "drivers/thermal/samsung", "drivers/scsi/ufs", "drivers/mmc/host/dw_mmc.c",
            "drivers/usb/dwc3", "drivers/staging/android", "drivers/soc/samsung", "drivers/cpufreq",
            "drivers/devfreq", "drivers/gpu/arm", "include/linux/sched", "Makefile")


def git(repo, *args, data=None):
    return subprocess.run(["git", "-C", repo, *args], input=data, capture_output=True)


def blob(rev, path):
    r = git(ref, "show", "%s:%s" % (rev, path))
    return r.stdout if r.returncode == 0 else None


def area(path):
    s = path.split("/")
    return "/".join(s[:2]) if len(s) > 2 else s[0]


def is_critical(path):
    return path.startswith(CRITICAL)


raw = git(ref, "diff", "--raw", "--no-renames", base, target).stdout.decode(errors="replace").splitlines()
entries = []
for line in raw:
    m = re.match(r":(\d+) (\d+) \w+ \w+ (\w)\t(.*)", line)
    if m:
        entries.append((m.group(3), m.group(4), m.group(2)))

stats = collections.Counter()
conflicts = []          # (path, regions)
by_area = collections.defaultdict(collections.Counter)
applied_conflicts = []


def write(path, data, mode=None):
    full = os.path.join(mint, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    existed = os.path.exists(full)
    with open(full, "wb") as f:
        f.write(data)
    if mode == "100755":
        os.chmod(full, 0o755)
    elif not existed:
        os.chmod(full, 0o644)


for st, path, newmode in entries:
    full = os.path.join(mint, path)
    ours = open(full, "rb").read() if os.path.isfile(full) else None
    cat = None
    if st == "A":
        theirs = blob(target, path)
        if ours is None:
            write(path, theirs, newmode); cat = "added"
        elif ours == theirs:
            cat = "already"
        else:
            cat = "conflict"; conflicts.append((path, 1))
    elif st == "D":
        b = blob(base, path)
        if ours is None:
            cat = "already"
        elif ours == b:
            os.remove(full); cat = "deleted"
        else:
            cat = "conflict"; conflicts.append((path, 1))
    else:  # M / T
        b, theirs = blob(base, path), blob(target, path)
        if ours is None:
            cat = "missing"
        elif ours == theirs:
            cat = "already"
        elif ours == b:
            write(path, theirs, newmode); cat = "fast-forward"
        elif b is None or theirs is None or b"\0" in ours or b"\0" in (b or b"") or b"\0" in (theirs or b""):
            cat = "conflict"; conflicts.append((path, 1))
        else:
            with tempfile.TemporaryDirectory() as td:
                fo, fb, ft = (os.path.join(td, n) for n in ("o", "b", "t"))
                open(fo, "wb").write(ours); open(fb, "wb").write(b); open(ft, "wb").write(theirs)
                r = git(td, "merge-file", "-p", "-L", "mint", "-L", "base", "-L", "upstream", fo, fb, ft)
                if r.returncode == 0:
                    write(path, r.stdout, newmode); cat = "merged"
                elif r.returncode > 0:
                    cat = "conflict"; conflicts.append((path, r.returncode))
                    if len(r.stdout) < 400000:
                        cp = os.path.join(CONF_DIR, path.replace("/", "__") + ".conflict")
                        open(cp, "wb").write(r.stdout)
                    if policy == "markers":
                        write(path, r.stdout, newmode)
                    elif policy == "upstream" and not is_critical(path):
                        r2 = git(td, "merge-file", "-p", "--theirs", "-L", "mint", "-L", "base", "-L", "upstream", fo, fb, ft)
                        write(path, r2.stdout, newmode); applied_conflicts.append(path)
                else:
                    cat = "error"
    stats[cat] += 1
    by_area[area(path)][cat] += 1

total = sum(stats.values())
lines = ["# Upstream merge: %s -> %s" % (base, target), "",
         "policy: `%s`" % policy, "", "| result | files |", "|---|---|"]
for k in ("fast-forward", "merged", "added", "deleted", "already", "missing", "conflict", "error"):
    lines.append("| %s | %d |" % (k, stats.get(k, 0)))
lines.append("| **total** | **%d** |" % total)
regions = sum(n for _, n in conflicts)
lines += ["", "Conflict files: **%d**, conflict regions: **%d**" % (len(conflicts), regions), ""]
if policy == "upstream":
    lines.append("Conflict files resolved to upstream (non-critical paths): %d" % len(applied_conflicts))
    lines.append("")
rows = [(a, c["conflict"]) for a, c in by_area.items() if c.get("conflict")]
lines += ["| area | conflict files | critical |", "|---|---|---|"]
for a, n in sorted(rows, key=lambda x: -x[1])[:40]:
    lines.append("| `%s` | %d | %s |" % (a, n, "yes" if is_critical(a + "/") else "") )
lines += ["", "<details><summary>All conflict files (regions)</summary>", "", "```"]
lines += ["%-4d %s%s" % (n, p, "  [critical]" if is_critical(p) else "") for p, n in sorted(conflicts, key=lambda x: -x[1])]
lines += ["```", "</details>", ""]
open(os.path.join(out, "merge_report.md"), "w").write("\n".join(lines))
json.dump({"stats": dict(stats), "conflicts": conflicts, "regions": regions,
           "resolved_to_upstream": applied_conflicts}, open(os.path.join(out, "merge_summary.json"), "w"), indent=1)
with open(os.path.join(out, "conflicts.tsv"), "w") as f:
    f.write("regions\tcritical\tpath\n")
    for p, n in sorted(conflicts, key=lambda x: -x[1]):
        f.write("%d\t%s\t%s\n" % (n, "yes" if is_critical(p) else "", p))
print("\n".join(lines[:18]))
