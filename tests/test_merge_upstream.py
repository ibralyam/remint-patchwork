import json, os, unittest
from helpers import Fixture, write, read, lines


class MergeUpstream(Fixture):
    def build(self):
        base = lines(1, 2, 3, 4, 5, 6, 7, 8)
        write(self.ref, "a_ff.c", base)
        write(self.ref, "b_merge.c", base)
        write(self.ref, "c_conflict.c", base)
        write(self.ref, "d_same.c", base)
        write(self.ref, "e_del.c", base)
        write(self.ref, "arch/x.c", base)
        self.commit(self.ref, "base", "base")
        write(self.ref, "a_ff.c", base + "upstream tail\n")
        write(self.ref, "b_merge.c", "upstream head\n" + base)
        write(self.ref, "c_conflict.c", base.replace("line 4", "upstream 4"))
        write(self.ref, "d_same.c", base + "shared\n")
        write(self.ref, "arch/x.c", base + "arch change\n")
        write(self.ref, "f_new.c", "new file\n")
        os.remove(os.path.join(self.ref, "e_del.c"))
        self.commit(self.ref, "target", "target")
        for p in ("a_ff.c", "b_merge.c", "c_conflict.c", "e_del.c", "arch/x.c"):
            write(self.mint, p, base)
        write(self.mint, "b_merge.c", base + "mint tail\n")
        write(self.mint, "c_conflict.c", base.replace("line 4", "mint 4"))
        write(self.mint, "d_same.c", base + "shared\n")
        self.base = base

    def merge(self, policy, exclude="", refdir=""):
        self.build()
        self.run_tool("merge_upstream.py", self.mint, self.ref, "base", "target", self.out, policy, exclude, refdir)
        return json.loads(read(self.out, "merge_summary.json"))

    def test_categories(self):
        s = self.merge("ours")["stats"]
        self.assertEqual(s["fast-forward"], 2)  # a_ff.c and arch/x.c
        self.assertEqual(s["merged"], 1)
        self.assertEqual(s["added"], 1)
        self.assertEqual(s["deleted"], 1)
        self.assertEqual(s["already"], 1)
        self.assertEqual(s["conflict"], 1)

    def test_fast_forward_added_deleted(self):
        self.merge("ours")
        self.assertTrue(read(self.mint, "a_ff.c").endswith("upstream tail\n"))
        self.assertEqual(read(self.mint, "f_new.c"), "new file\n")
        self.assertFalse(os.path.exists(os.path.join(self.mint, "e_del.c")))

    def test_three_way_merge_keeps_both_sides(self):
        self.merge("ours")
        text = read(self.mint, "b_merge.c")
        self.assertTrue(text.startswith("upstream head\n"))
        self.assertTrue(text.endswith("mint tail\n"))

    def test_policy_ours_keeps_mint_hunk(self):
        r = self.merge("ours")
        self.assertIn("mint 4", read(self.mint, "c_conflict.c"))
        self.assertNotIn("upstream 4", read(self.mint, "c_conflict.c"))
        self.assertEqual([p for p, _ in r["resolved_to_mint"]], ["c_conflict.c"])

    def test_policy_keep_mint_leaves_file(self):
        self.merge("keep-mint")
        self.assertEqual(read(self.mint, "c_conflict.c"), self.base.replace("line 4", "mint 4"))

    def test_policy_markers_writes_markers(self):
        self.merge("markers")
        text = read(self.mint, "c_conflict.c")
        self.assertIn("<<<<<<< mint", text)
        self.assertIn(">>>>>>> upstream", text)

    def test_policy_upstream_takes_theirs_outside_critical(self):
        r = self.merge("upstream")
        self.assertIn("upstream 4", read(self.mint, "c_conflict.c"))
        self.assertEqual(r["resolved_to_upstream"], ["c_conflict.c"])

    def test_exclude_prefix_is_never_merged(self):
        r = self.merge("ours", exclude="arch/")
        self.assertEqual(read(self.mint, "arch/x.c"), self.base)
        self.assertEqual(r["excluded"], ["arch/x.c"])
        self.assertEqual(r["stats"]["excluded"], 1)

    def test_policy_ref_uses_reference_tree(self):
        self.build()
        refdir = os.path.join(self.tmp, "reftree")
        write(refdir, "c_conflict.c", "hand merged\n")
        self.run_tool("merge_upstream.py", self.mint, self.ref, "base", "target", self.out, "ref", "", refdir)
        self.assertEqual(read(self.mint, "c_conflict.c"), "hand merged\n")
        tsv = read(self.out, "ref_decisions.tsv")
        self.assertIn("ref-hand-merged\tc_conflict.c", tsv)

    def test_policy_ref_falls_back_to_ours(self):
        self.build()
        refdir = os.path.join(self.tmp, "emptyref")
        os.makedirs(refdir)
        self.run_tool("merge_upstream.py", self.mint, self.ref, "base", "target", self.out, "ref", "", refdir)
        self.assertIn("mint 4", read(self.mint, "c_conflict.c"))
        self.assertIn("absent-in-ref->ours", read(self.out, "ref_decisions.tsv"))

    def adopt_fixture(self):
        self.build()
        refdir = os.path.join(self.tmp, "reftree")
        write(refdir, "arch/x.c", "ref arch\n")
        write(refdir, "arch/only_ref.c", "only in ref\n")
        write(refdir, "b_merge.c", "ref b\n")
        return refdir

    def test_adopt_replaces_merged_files_from_reference(self):
        refdir = self.adopt_fixture()
        self.run_tool("merge_upstream.py", self.mint, self.ref, "base", "target", self.out, "ours", "", refdir, "arch/")
        self.assertEqual(read(self.mint, "arch/x.c"), "ref arch\n")
        self.assertEqual(read(self.mint, "arch/only_ref.c"), "only in ref\n")
        self.assertTrue(read(self.mint, "b_merge.c").endswith("mint tail\n"))  # outside the prefix
        r = json.loads(read(self.out, "merge_summary.json"))
        self.assertEqual(sorted(r["adopted"]), ["arch/only_ref.c", "arch/x.c"])
        self.assertIn("Adopted from the reference tree", read(self.out, "merge_report.md"))

    def test_adopt_accepts_a_single_file_and_skips_excluded(self):
        refdir = self.adopt_fixture()
        self.run_tool("merge_upstream.py", self.mint, self.ref, "base", "target", self.out, "ours", "arch/", refdir, "b_merge.c,arch/x.c")
        self.assertEqual(read(self.mint, "b_merge.c"), "ref b\n")
        self.assertEqual(read(self.mint, "arch/x.c"), self.base)  # excluded wins

    def test_policy_ref_adopts_siblings_of_reference_resolved_files(self):
        base = lines(1, 2, 3, 4, 5, 6, 7, 8)
        write(self.ref, "drv/x.h", base)
        write(self.ref, "drv/x.c", base)
        self.commit(self.ref, "base", "base")
        write(self.ref, "drv/x.h", base.replace("line 4", "upstream 4"))
        write(self.ref, "drv/x.c", base + "upstream c\n")
        self.commit(self.ref, "target", "target")
        write(self.mint, "drv/x.h", base.replace("line 4", "mint 4"))
        write(self.mint, "drv/x.c", base)
        refdir = os.path.join(self.tmp, "reftree")
        write(refdir, "drv/x.h", "ref header\n")
        write(refdir, "drv/x.c", "ref source\n")
        self.run_tool("merge_upstream.py", self.mint, self.ref, "base", "target", self.out, "ref", "", refdir, "")
        self.assertEqual(read(self.mint, "drv/x.h"), "ref header\n")
        self.assertEqual(read(self.mint, "drv/x.c"), "ref source\n")  # would be upstream-merged otherwise
        self.assertEqual(json.loads(read(self.out, "merge_summary.json"))["adopted"], ["drv/x.c"])

    def test_policy_ref_first_prefers_reference_files(self):
        self.build()
        refdir = os.path.join(self.tmp, "reftree")
        write(refdir, "b_merge.c", "ref b\n")
        write(refdir, "c_conflict.c", "ref c\n")
        write(refdir, "e_del.c", "ref still has it\n")
        self.run_tool("merge_upstream.py", self.mint, self.ref, "base", "target", self.out, "ref-first", "", refdir)
        self.assertEqual(read(self.mint, "b_merge.c"), "ref b\n")  # reference wins even when a clean merge exists
        self.assertEqual(read(self.mint, "c_conflict.c"), "ref c\n")
        self.assertEqual(read(self.mint, "e_del.c"), "ref still has it\n")  # upstream deleted it, reference kept it
        self.assertTrue(read(self.mint, "a_ff.c").endswith("upstream tail\n"))  # not in the reference: merged
        self.assertTrue(os.path.isfile(os.path.join(self.mint, "f_new.c")))
        s = json.loads(read(self.out, "merge_summary.json"))["stats"]
        self.assertEqual(s["ref"], 3)

    def test_policy_ref_first_deletes_when_reference_lacks_file(self):
        self.build()
        refdir = os.path.join(self.tmp, "emptyref")
        os.makedirs(refdir)
        self.run_tool("merge_upstream.py", self.mint, self.ref, "base", "target", self.out, "ref-first", "", refdir)
        self.assertFalse(os.path.exists(os.path.join(self.mint, "e_del.c")))
        self.assertIn("mint 4", read(self.mint, "c_conflict.c"))  # fallback is `ours`

    def test_adopt_star_copies_reference_files_the_range_does_not_touch(self):
        self.build()
        write(self.mint, "untouched.h", "mint\n")
        write(self.mint, "arch/arm64/configs/a50_defconfig", "mint config\n")
        refdir = os.path.join(self.tmp, "reftree")
        write(refdir, "untouched.h", "ref\n")
        write(refdir, "ref_only.h", "ref only\n")
        write(refdir, "arch/arm64/configs/a50_defconfig", "ref config\n")
        write(refdir, "Documentation/x.rst", "doc\n")
        os.makedirs(os.path.join(refdir, "scripts/dtc/include-prefixes"))
        os.symlink("../../../arch", os.path.join(refdir, "scripts/dtc/include-prefixes/arm"))
        self.run_tool("merge_upstream.py", self.mint, self.ref, "base", "target", self.out, "ref-first", "", refdir, "*")
        self.assertEqual(read(self.mint, "untouched.h"), "ref\n")
        self.assertEqual(read(self.mint, "ref_only.h"), "ref only\n")
        self.assertEqual(read(self.mint, "arch/arm64/configs/a50_defconfig"), "mint config\n")  # skipped
        self.assertFalse(os.path.exists(os.path.join(self.mint, "Documentation")))
        self.assertFalse(os.path.exists(os.path.join(self.mint, "scripts/dtc/include-prefixes/arm")))

    def test_adopt_without_reference_does_nothing(self):
        self.build()
        self.run_tool("merge_upstream.py", self.mint, self.ref, "base", "target", self.out, "ours", "", "", "arch/")
        self.assertEqual(json.loads(read(self.out, "merge_summary.json"))["adopted"], [])

    def test_reports_are_written(self):
        self.merge("ours")
        for f in ("merge_report.md", "merge_summary.json", "conflicts.tsv"):
            self.assertTrue(os.path.isfile(os.path.join(self.out, f)), f)
        self.assertTrue(os.path.isfile(os.path.join(self.out, "conflict_files", "c_conflict.c.conflict")))
        self.assertIn("c_conflict.c", read(self.out, "conflicts.tsv"))


if __name__ == "__main__":
    unittest.main()
