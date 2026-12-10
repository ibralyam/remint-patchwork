# Re: Mint - kernel 4.14.357 upgrade report (GitHub Actions)

Measures how much of newer upstream 4.14.y and OpenELA 4.14.357 conflicts with the Mint source,
before any real merge is attempted. One file does everything: `.github/workflows/upgrade-report.yml`.

## Setup (2 minutes)
1. github.com -> New repository -> `Re-Mint-upgrade` (public).
2. **Add file -> Create new file**. Type the name `.github/workflows/upgrade-report.yml`
   (typing the slashes creates the folders). Paste the contents of `upgrade-report.yml`, then Commit.
   Do not use "Upload files": the hidden `.github` folder is often dropped.
3. **Settings -> Actions -> General**: allow actions, Save.
4. **Actions** tab -> "Re-Mint 4.14 upgrade report". The first run starts by itself (file-level, ~5-10 min).
5. For the commit-level simulation: **Run workflow**, tick `commit_level` (about 20-40 min).
6. Read the result in the run's **Summary** page. The `upgrade-report` artifact has JSON/CSV details.

## What it reports
- File-level: for each target tag, every changed file is tested against the Mint tree
  (`clean`, `already` present, `fuzzy`, `conflict`, `missing`, `binary`), plus failed hunks and the
  conflict areas split into Samsung-sensitive paths and the rest.
- Commit-level: each upstream/OpenELA commit between Mint's base tag and `v4.14.357-openela`
  is applied in order onto the Mint tree (applied / fuzzy / already / missing / conflict).

## How to read it
- `git apply` is stricter than a real 3-way merge, so conflict counts are an upper bound.
- After a conflicting commit, later dependent commits also fail (cascade), as in a real cherry-pick series.
- `already` means Mint already contains the change (nothing to do).
- The base tag is read from Mint's Makefile. Override it with the `base_tag` input if needed.

## Sources
- Upstream stable: git.kernel.org stable tree, fallback github.com/gregkh/linux
- OpenELA 4.14.y: github.com/openela/kernel-lts (branch linux-4.14.y, tags `v4.14.N-openela`)
- Mint source: github.com/FreshROMs/android_kernel_samsung_exynos9610_mint (archived upstream)

## Local use
`python3 tools/analyze_files.py <mint_dir> <ref_repo> <base_tag> <tag1,tag2> <out_dir>`
`python3 tools/analyze_commits.py <mint_dir> <patch_stream> <out_dir>` (modifies the Mint tree; use a throwaway copy)

By ibralyam - t.me/ibralyam - github.com/ibralyam
