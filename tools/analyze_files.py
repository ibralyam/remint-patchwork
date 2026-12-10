#!/usr/bin/env python3
"""File-level upgrade analysis.

usage: analyze_files.py <mint_dir> <ref_repo> <base_tag> <target1,target2,...> <out_dir>

For every target, diff <base_tag>..<target> in <ref_repo> and test each file diff
against the Mint working tree with `git apply --check`:
  clean     applies as-is
  already   reverse-applies cleanly (Mint already contains this change)
  fuzzy     applies only with reduced context (-C1)
  conflict  does not apply
  missing   the file does not exist in Mint (or was deleted there)
  binary    binary diff (not analysed)
"""
import collections, json, os, re, subprocess, sys

mint, ref, base, targets, out = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4].split(","), sys.argv[5]
os.makedirs(out, exist_ok=True)

SAMSUNG = ("arch/arm64", "drivers/soc/samsung", "drivers/gpu/arm", "drivers/cpufreq", "drivers/devfreq",
           "kernel/sched", "drivers/staging", "drivers/media", "drivers/video", "sound/soc/samsung",
           "drivers/thermal", "drivers/mmc", "drivers/scsi/ufs", "drivers/usb", "security", "include/linux/sched")


def git(repo, *args, data=None):
    return subprocess.run(["git", "-C", repo, *args], input=data, capture_output=True)


def split_diff(blob):
    parts = re.split(rb"(?m)^(?=diff --git )", blob)
    res = []
    for p in parts:
        m = re.match(rb"diff --git a/(.*?) b/(.*)\n", p)
        if m:
            res.append((m.group(2).decode(errors="replace"), p))
    return res


def area(path):
    segs = path.split("/")
    return "/".join(segs[:2]) if len(segs) > 2 else segs[0]


summary = {}
for target in targets:
    target = target.strip()
    raw = git(ref, "diff", "--no-renames", "--full-index", base, target).stdout
    files = split_diff(raw)
    stats = collections.Counter()
    by_area = collections.defaultdict(collections.Counter)
    conflicts = []
    hunks_failed = 0
    for path, patch in files:
        if b"GIT binary patch" in patch or b"\nBinary files" in patch:
            cat = "binary"
        else:
            r = git(mint, "apply", "--check", "--whitespace=nowarn", "-", data=patch)
            if r.returncode == 0:
                cat = "clean"
            else:
                err = r.stderr.decode(errors="replace")
                if "No such file" in err or "does not exist in index" in err:
                    cat = "missing"
                elif git(mint, "apply", "--check", "-R", "--whitespace=nowarn", "-", data=patch).returncode == 0:
                    cat = "already"
                elif git(mint, "apply", "--check", "-C1", "--whitespace=nowarn", "-", data=patch).returncode == 0:
                    cat = "fuzzy"
                else:
                    cat = "conflict"
                    n = err.count("patch failed")
                    hunks_failed += max(n, 1)
                    conflicts.append((path, max(n, 1)))
        stats[cat] += 1
        by_area[area(path)][cat] += 1
    summary[target] = {"files": len(files), "stats": dict(stats), "hunks_failed": hunks_failed}
    with open(os.path.join(out, "files_%s.json" % target.replace("/", "_")), "w") as f:
        json.dump({"stats": dict(stats), "conflicts": conflicts,
                   "by_area": {k: dict(v) for k, v in by_area.items()}}, f, indent=1)

    lines = ["### %s  (base %s)" % (target, base), "",
             "| category | files |", "|---|---|"]
    for k in ("clean", "already", "fuzzy", "conflict", "missing", "binary"):
        lines.append("| %s | %d |" % (k, stats.get(k, 0)))
    lines.append("| **total** | **%d** |" % len(files))
    lines += ["", "Failed hunks (conflict files): **%d**" % hunks_failed, ""]
    sam = [(a, c) for a, c in by_area.items() if c.get("conflict") and a.startswith(SAMSUNG)]
    other = [(a, c) for a, c in by_area.items() if c.get("conflict") and not a.startswith(SAMSUNG)]
    for title, rows in (("Conflicts in Samsung-sensitive areas", sam), ("Conflicts elsewhere", other)):
        if rows:
            lines += ["**%s**" % title, "", "| area | conflict files |", "|---|---|"]
            for a, c in sorted(rows, key=lambda x: -x[1]["conflict"])[:30]:
                lines.append("| `%s` | %d |" % (a, c["conflict"]))
            lines.append("")
    lines += ["<details><summary>Conflict file list</summary>", "", "```"]
    lines += ["%s (%d hunks)" % (p, n) for p, n in sorted(conflicts)[:400]]
    lines += ["```", "</details>", ""]
    open(os.path.join(out, "report_%s.md" % target.replace("/", "_")), "w").write("\n".join(lines))
    print("\n".join(lines[:14]))

json.dump(summary, open(os.path.join(out, "summary.json"), "w"), indent=1)
