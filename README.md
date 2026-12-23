# Re: Mint - upgrade merge (4.14.194 -> 4.14.357 OpenELA) via GitHub Actions

One file does everything: `.github/workflows/upgrade-merge.yml`.

## What it does
1. Clones the Mint source and reads its base version (4.14.194).
2. Fetches the base tag and the target tag (default `v4.14.357-openela`) shallowly.
3. For every file changed upstream, does a real three-way merge
   (Mint version + base version + upstream version, `git merge-file`):
   fast-forward, merged, added, deleted, already present, missing, conflict.
4. Conflicting files are handled by `policy`:
   - `ref` (default): copy the file from a **reference tree** that already carries the same upstream range
     on a Mint-derived source. Default reference: `shumway66/android_kernel_samsung_exynos9610_mint` tag `v3.0`
     (Linux 4.14.357 OpenELA, a fork of FreshROMs Mint). `ref_decisions.tsv` says, per file, whether the
     reference took the upstream side, kept Mint's, or merged by hand. Files absent in the reference fall back to `ours`.
   - `ref-first`: for every file the upstream range touches, the reference tree's version is used when it has the
     file; only files the reference lacks are merged (conflicts as `ours`). The result matches a tree that is known to
     build, plus Mint-only files. It also adopts reference files the range does not touch (`adopt` = `*`, minus
     defconfigs, build scripts, docs, tools), e.g. `classmap.h` has to match `capability.h` (build-log 8). Use it when `ref` stops at mixed upstream/Mint halves (see build-log 7: random.c rewrite).
   - `ours` (default): every non-conflicting upstream change is merged; in conflicting hunks the Mint side is kept
     (Mint carries many 4.19/5.x backports that the plain 4.14 stable code would undo).
   - `keep-mint`: the whole file stays as Mint's; it is listed for manual porting.
   - `upstream`: take the upstream side, except in critical Samsung paths (sched, mm, arm64, selinux...).
   - `markers`: write conflict markers (the build will fail; for manual editing).
   `adopt` (policy `ref` only, default `arch/arm64/include,arch/arm64/kernel,arch/arm64/mm,include/linux/cred.h,kernel/cred.c,include/linux/overflow.h,include/linux/random.h,drivers/char/random.c,net/wireguard`)
   copies those paths from the reference tree after the merge. A per-file merge can take the upstream half of a
   change in one file and the Mint half in another (seen in build-log 6: `cred.h` with `atomic_long_t usage` but an
   `atomic_inc_not_zero` call, and `kvm_host.h` using a Spectre-BHB helper that does not exist in the arm64 tree).
   Policy `ref` also adopts the `.c/.h/.S` siblings of every file it took from the reference (build-log 7:
   `rt5665.h` from the reference with `rt5665.c` merged from upstream). The reference tree does not carry the
   upstream random.c rewrite, so `random.h`, `random.c` and WireGuard's compat layer stay as in the reference.
   Set `adopt` to `none` to turn the prefix list off.
   `exclude` lists path prefixes that are never merged (default `arch/,Makefile,include/linux/cred.h,kernel/cred.c`).
5. Sets SUBLEVEL, then (optional) builds a flashable zip with Mint's own `build.sh` (root = Mint's RKSU).

## Setup
1. Repo -> **Add file -> Create new file**, name `.github/workflows/upgrade-merge.yml`, paste `upgrade-merge.yml`, Commit.
2. **Actions -> Re-Mint upgrade -> Run workflow**.
3. First run: untick `build` (about 5 min) and read the **Summary** page.
4. Then run again with `build` ticked. `keep_going` (default on) builds with `make -k`, so one run lists ALL
   compile errors. The Summary shows the unique errors and the failing files; send that page.

## Reference trees that already run 4.14.357 on A50
- `shumway66/android_kernel_samsung_exynos9610_mint` (Mint fork, tag `v3.0`, branch `ultimate-a50`).
- `SOVR-Technologies/SOVR-Kernel-A50` (Mint-derived, 4.14.357 OpenELA + ELTS backports).
Quick path without any merge: run the build workflow (`remint.yml`) with `source_repo` /
`source_ref` pointing at one of them.

## Artifacts
- `merge-report`: `merge_report.md`, `merge_summary.json`, `conflicts.tsv` (regions per file, critical flag)
  and `conflict_files/` (each conflicting file with Mint/upstream markers).
- `Re-Mint-<tag>-<selinux>`: the zip.
- `build-log`.

## Notes
- A clean merge can still break the build when upstream code relies on something Samsung changed.
  The build log shows it; fixes go in as small follow-up patches.
- SELinux `permissive` is insecure; use it only for debugging.

## Tests
```
python3 -m unittest discover -s tests -v
```
The tests build tiny git repos in a temp dir and run each tool on them: every merge policy, every
file/commit category, and a check that the root `upgrade-*.yml` copies match `.github/workflows/`.
If you edit a workflow, edit `.github/workflows/<name>.yml` and copy it over the root file.
CI (`.github/workflows/tests.yml`) runs the same on every push.

By ibralyam - t.me/ibralyam - github.com/ibralyam
