# Changelog

## Unreleased
- `adopt` accepts `*` (whole reference tree minus defconfigs, build scripts, docs, tools, KernelSU); default for `ref-first`. Fourth run stopped at `classmap.h`: touched `capability.h` came from the reference, untouched `classmap.h` stayed Mint.
- Add policy `ref-first`: the reference tree's file wins for every file the upstream range touches. Third 4.14.357 run still failed on the upstream random.c rewrite (drbg, random32, irq/handle, init/main, hw_random).
- Policy `ref` adopts `.c/.h/.S` siblings of reference-resolved files; default `adopt` now also covers overflow.h, random.h, random.c and net/wireguard (second 4.14.357 run: 199 errors from `struct_size`, WireGuard compat and `rt5665`).
- Add `tools/embed_merge_tool.py` to keep the workflow copy of the merge tool in sync.
- Add `adopt` (merge_upstream.py `adopt_prefixes`): copy cred and arm64 files from the reference tree after the merge. Fixes the `cred.h` and `kvm_host.h` compile errors of the first 4.14.357 run.
- Add a test that the tool embedded in `upgrade-merge.yml` equals `tools/merge_upstream.py`.
- Add unit tests for `merge_upstream.py`, `analyze_files.py` and `analyze_commits.py`.
- Add a test that keeps the root workflow copies in sync with `.github/workflows/`.
- Add a `tests` workflow (compile, YAML check, unit tests).
- Add `.gitignore`; document the test run in the README.

## 2026-12-17
- Upgrade and upstream merge kit v3: reference-tree policy (`ref`), exclude list, build with `make -k`.

## 2026-12-12
- Add the upgrade and upstream merge workflow kit.

## 2026-12-10
- Initial Re-Mint 4.14.357-openela patchwork analyzer.
