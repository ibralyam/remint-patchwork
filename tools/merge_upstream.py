#!/usr/bin/env python3
"""Three-way file merge of an upstream kernel range into the Mint working tree.

usage: merge_upstream.py <mint_dir> <ref_repo> <base_tag> <target_tag> <out_dir> <policy> [exclude_prefixes] [reference_tree_dir] [adopt_prefixes]

For every file changed between <base_tag> and <target_tag> in <ref_repo>, merge
(Mint version, base version, upstream version) with `git merge-file`.

policy (what to do with files that have real conflicts):
  keep-mint   leave the whole Mint file untouched, list it for manual porting
  ours        merge every non-conflicting upstream change, and in conflicting hunks keep the Mint side
              (recommended: Mint carries many 4.19/5.x backports that the 4.14 stable code would undo)
  ref         for conflicting files, copy the version from a reference tree that already carries the same
              upstream range on a Mint-derived source (e.g. a Mint fork at 4.14.357); falls back to `ours`
              when the file is not in the reference. Decisions are written to ref_decisions.tsv
  ref-first   for every file the upstream range touches, use the reference tree's version when it has the file
              (so the result matches a tree known to build); files the reference lacks are merged like `ours`;
              files deleted upstream are deleted unless the reference still has them
  upstream    take the upstream side for conflicting hunks, except in CRITICAL paths (kept as Mint)
  markers     write the file with conflict markers (the build will fail; for manual editing)

exclude_prefixes: comma separated path prefixes that are never merged (the Mint file is kept as is).

adopt_prefixes: comma separated path prefixes (needs reference_tree_dir). After the merge, every file of the
reference tree under these prefixes replaces the merged file. Use it for code whose files must match each other
exactly (cred.h + cred.c, arm64 headers): a per-file merge can mix upstream and Mint halves of one change.
Files that are excluded are never adopted; files missing from the reference are left as merged.

adopt_prefixes may be `*`: every file of the reference tree (except SKIP_ADOPT: build scripts, defconfigs, docs, tools,
toolchain, KernelSU) replaces the Mint file. With policy ref-first this also covers files the upstream range does not
touch but the reference changed (e.g. classmap.h must match capability.h).

policy ref also adopts the siblings of every file it took from the reference: same directory, same name,
extension .c/.h/.S (a header resolved from the reference with a source file merged from upstream does not compile,
e.g. rt5665.h without rt5665.c).
"""
import collections, json, os, re, subprocess, sys, tempfile

mint, ref, base, target, out, policy = sys.argv[1:7]
exclude = tuple(x for x in (sys.argv[7].split(",") if len(sys.argv) > 7 else []) if x)
refdir = sys.argv[8] if len(sys.argv) > 8 and sys.argv[8] else ""
adopt = tuple(x for x in (sys.argv[9].split(",") if len(sys.argv) > 9 else []) if x)
adopted = []
ref_decisions = []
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
excluded = []
resolved_ours = []


def ref_pick(path, ours, theirs):
    """Return (bytes|None, label). None = reference has no such file."""
    if not refdir:
        return None, "no-ref"
    rp = os.path.join(refdir, path)
    if not os.path.isfile(rp):
        return None, "absent-in-ref"
    data = open(rp, "rb").read()
    if theirs is not None and data == theirs:
        label = "ref==upstream"
    elif ours is not None and data == ours:
        label = "ref==mint"
    else:
        label = "ref-hand-merged"
    return data, label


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
    if exclude and path.startswith(exclude):
        stats["excluded"] += 1
        by_area[area(path)]["excluded"] += 1
        excluded.append(path)
        continue
    full = os.path.join(mint, path)
    ours = open(full, "rb").read() if os.path.isfile(full) else None
    cat = None
    rp = os.path.join(refdir, path) if refdir else ""
    if policy == "ref-first" and refdir and os.path.isfile(rp) and not os.path.islink(rp) and not (st != "A" and ours is None):
        data = open(rp, "rb").read()
        if ours == data:
            cat = "already"
        else:
            write(path, data, newmode); cat = "ref"
    elif policy == "ref-first" and refdir and st == "D":
        if ours is not None:
            os.remove(full); cat = "deleted"
        else:
            cat = "already"
    elif st == "A":
        theirs = blob(target, path)
        if ours is None:
            write(path, theirs, newmode); cat = "added"
        elif ours == theirs:
            cat = "already"
        else:
            cat = "conflict"; conflicts.append((path, 1))
            if policy == "ref":
                data, lab = ref_pick(path, ours, theirs)
                ref_decisions.append((path, lab))
                if data is not None:
                    write(path, data, newmode)
    elif st == "D":
        b = blob(base, path)
        if ours is None:
            cat = "already"
        elif ours == b:
            os.remove(full); cat = "deleted"
        else:
            cat = "conflict"; conflicts.append((path, 1))
            if policy == "ref":
                rp = os.path.join(refdir, path) if refdir else ""
                if refdir and not os.path.exists(rp):
                    os.remove(full); ref_decisions.append((path, "ref-deleted"))
                else:
                    ref_decisions.append((path, "ref-kept"))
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
            if policy == "ref":
                data, lab = ref_pick(path, ours, theirs)
                ref_decisions.append((path, lab))
                if data is not None:
                    write(path, data, newmode)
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
                    elif policy == "ref":
                        data, lab = ref_pick(path, ours, theirs)
                        if data is not None:
                            write(path, data, newmode); ref_decisions.append((path, lab))
                        else:
                            r2 = git(td, "merge-file", "-p", "--ours", "-L", "mint", "-L", "base", "-L", "upstream", fo, fb, ft)
                            write(path, r2.stdout, newmode); ref_decisions.append((path, lab + "->ours"))
                    elif policy in ("ours", "ref-first"):
                        r2 = git(td, "merge-file", "-p", "--ours", "-L", "mint", "-L", "base", "-L", "upstream", fo, fb, ft)
                        write(path, r2.stdout, newmode); resolved_ours.append((path, r.returncode))
                    elif policy == "upstream" and not is_critical(path):
                        r2 = git(td, "merge-file", "-p", "--theirs", "-L", "mint", "-L", "base", "-L", "upstream", fo, fb, ft)
                        write(path, r2.stdout, newmode); applied_conflicts.append(path)
                else:
                    cat = "error"
    stats[cat] += 1
    by_area[area(path)][cat] += 1

SKIP_ADOPT = (".git", ".elts", "arch/arm64/configs", "kernel/configs", "build.sh", "build_ultimate.sh", "build.sh.bak",
              "build.log", "built", "built2", "toolchain", "README", "README_ULTIMATE.md", "Documentation", "tools",
              "scripts/dtc/include-prefixes", "KernelSU", "drivers/kernelsu")


def skipped(rel):
    return any(rel == k or rel.startswith(k + "/") for k in SKIP_ADOPT)


TOOK_REF = ("ref==upstream", "ref==mint", "ref-hand-merged")


def ref_siblings():
    out = []
    for path, label in ref_decisions:
        if label not in TOOK_REF:
            continue
        stem = os.path.splitext(path)[0]
        out += [stem + e for e in (".c", ".h", ".S") if stem + e != path and os.path.isfile(os.path.join(refdir, stem + e))]
    return out


def adopt_from_ref():
    todo = []
    for prefix in adopt:
        top = refdir if prefix == "*" else os.path.join(refdir, prefix)
        if os.path.isfile(top):
            todo.append(prefix)
        else:
            for dp, dn, fn in os.walk(top):
                rel_dir = os.path.relpath(dp, refdir)
                dn[:] = [d for d in dn if not (prefix == "*" and skipped(os.path.normpath(os.path.join(rel_dir, d))))]
                todo += [os.path.relpath(os.path.join(dp, f), refdir) for f in fn
                         if not (prefix == "*" and skipped(os.path.relpath(os.path.join(dp, f), refdir)))]
    if policy == "ref":
        todo += ref_siblings()
    for rel in sorted(set(todo)):
        src = os.path.join(refdir, rel)
        if os.path.islink(src) or (exclude and rel.startswith(exclude)):
            continue
        dst = os.path.join(mint, rel)
        if os.path.isfile(dst) and os.path.getsize(dst) == os.path.getsize(src):
            with open(src, "rb") as a, open(dst, "rb") as b:
                if a.read() == b.read():
                    continue
        with open(src, "rb") as a:
            data = a.read()
        write(rel, data, "100755" if os.access(src, os.X_OK) else None)
        adopted.append(rel)

if refdir and (adopt or policy == "ref"):
    adopt_from_ref()

total = sum(stats.values())
lines = ["# Upstream merge: %s -> %s" % (base, target), "",
         "policy: `%s`" % policy, "", "| result | files |", "|---|---|"]
for k in ("ref", "fast-forward", "merged", "added", "deleted", "already", "missing", "excluded", "conflict", "error"):
    lines.append("| %s | %d |" % (k, stats.get(k, 0)))
lines.append("| **total** | **%d** |" % total)
regions = sum(n for _, n in conflicts)
lines += ["", "Conflict files: **%d**, conflict regions: **%d**" % (len(conflicts), regions), ""]
if policy == "upstream":
    lines.append("Conflict files resolved to upstream (non-critical paths): %d" % len(applied_conflicts))
    lines.append("")
if policy == "ref":
    cnt = collections.Counter(l for _, l in ref_decisions)
    lines.append("Conflict files resolved from the reference tree: %s" % dict(cnt))
    lines.append("")
    with open(os.path.join(out, "ref_decisions.tsv"), "w") as f:
        f.write("decision\tpath\n")
        for p, l in sorted(ref_decisions, key=lambda x: (x[1], x[0])):
            f.write("%s\t%s\n" % (l, p))
if policy in ("ours", "ref-first"):
    lines.append("Conflict hunks kept as Mint in %d files (the upstream side of those hunks is NOT applied)" % len(resolved_ours))
    lines.append("")
if adopted:
    lines.append("Adopted from the reference tree (`%s` + siblings of reference-resolved files): %d files" % (", ".join(adopt), len(adopted)))
    lines.append("")
if excluded:
    lines.append("Excluded from the merge (kept as Mint): %d files under `%s`" % (len(excluded), ", ".join(exclude)))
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
           "resolved_to_upstream": applied_conflicts, "resolved_to_mint": resolved_ours, "excluded": excluded, "adopted": adopted, "ref_decisions": ref_decisions}, open(os.path.join(out, "merge_summary.json"), "w"), indent=1)
with open(os.path.join(out, "conflicts.tsv"), "w") as f:
    f.write("regions\tcritical\tpath\n")
    for p, n in sorted(conflicts, key=lambda x: -x[1]):
        f.write("%d\t%s\t%s\n" % (n, "yes" if is_critical(p) else "", p))
print("\n".join(lines[:18]))
