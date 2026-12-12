# Re: Mint - upgrade merge (4.14.194 -> 4.14.357 OpenELA) via GitHub Actions

One file does everything: `.github/workflows/upgrade-merge.yml`.

## What it does
1. Clones the Mint source and reads its base version (4.14.194).
2. Fetches the base tag and the target tag (default `v4.14.357-openela`) shallowly.
3. For every file changed upstream, does a real three-way merge
   (Mint version + base version + upstream version, `git merge-file`):
   fast-forward, merged, added, deleted, already present, missing, conflict.
4. Conflicting files are handled by `policy`:
   - `keep-mint` (default): the file stays as Mint's; it is listed for manual porting.
   - `upstream`: take the upstream side, except in critical Samsung paths (sched, mm, arm64, selinux...).
   - `markers`: write conflict markers (the build will fail; for manual editing).
5. Sets SUBLEVEL, then (optional) builds a flashable zip with Mint's own `build.sh` (root = Mint's RKSU).

## Setup
1. Repo -> **Add file -> Create new file**, name `.github/workflows/upgrade-merge.yml`, paste `upgrade-merge.yml`, Commit.
2. **Actions -> Re-Mint upgrade -> Run workflow**.
3. First run: untick `build` (about 5 min) and read the **Summary** page.
4. Then run again with `build` ticked. If the build fails, send the last 60 lines of the failing step.

## Artifacts
- `merge-report`: `merge_report.md`, `merge_summary.json`, `conflicts.tsv` (regions per file, critical flag)
  and `conflict_files/` (each conflicting file with Mint/upstream markers).
- `Re-Mint-<tag>-<selinux>`: the zip.
- `build-log`.

## Notes
- A clean merge can still break the build when upstream code relies on something Samsung changed.
  The build log shows it; fixes go in as small follow-up patches.
- SELinux `permissive` is insecure; use it only for debugging.

By ibralyam - t.me/ibralyam - github.com/ibralyam
