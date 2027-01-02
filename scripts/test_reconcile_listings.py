"""Run with PROVIDERS_PREVIEW_ROOT set to the #21 checkout to include full replay."""
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest


repair = runpy.run_path(str(Path(__file__).with_name("reconcile_listings.py")))
DELETED = "ngrok-free-dev"
ROOT = os.environ.get("PROVIDERS_PREVIEW_ROOT")


class Review(unittest.TestCase):
    def test_local_rules(self):
        """WHO: Regression test.
        WHAT: Reject stale slugs, rank gaps and truncated caps.
        HOW: Change one field of a complete miniature list per case.
        WHY: A pinned snapshot alone cannot exercise a successful full rebuild.
        IN: Inline fixtures.
        OUT: Failing assertion on any deviation.
        EFFECTS: None.
        COST: Constant.
        EXAMPLES: Removing a row without refilling a capped list fails.
        """
        inspect = runpy.run_path(str(Path(__file__).with_name("check_listings.py")))["inspect_index"]
        name = "providers-industry-industrial"
        rows = [dict(slug=str(i), rank=i) for i in range(1, 1001)]
        data = dict(total=1779, shown=1000, limit=1000, bands=[dict(count=1779, shown=1000, providers=rows)])
        self.assertEqual(inspect(name, data, {"absent"})["errors"], [])
        self.assertEqual(inspect(name, data, {"21"})["errors"], ["removed"])
        rows[0]["rank"] = 3
        self.assertEqual(inspect(name, data, {"absent"})["errors"], ["rank"])
        rows[0]["rank"] = 1
        rows.pop()
        data["shown"] = data["bands"][0]["shown"] = 999
        self.assertEqual(inspect(name, data, {"absent"})["errors"], ["band_coverage"])
        self.assertEqual(inspect("providers", {"0-9": rows}, {"1"})["excluded_rows"], 1)

    def test_guard(self):
        """WHO: Offline reviewer.
        WHAT: Protect an existing directory and an incomplete input.
        HOW: Supply a sentinel, then a partial input and require refusal.
        WHY: Review failures must leave no published directory.
        IN: Temporary empty tree.
        OUT: Assertions on refusals and the untouched sentinel.
        EFFECTS: Temporary files only.
        COST: Constant.
        EXAMPLES: An existing empty directory stays empty.
        """
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "empty"
            target = root / "existing"
            source.mkdir()
            target.mkdir()
            with self.assertRaisesRegex(ValueError, "already exists"):
                repair["reconcile"](source, target)
            self.assertEqual(list(target.iterdir()), [])
            with self.assertRaisesRegex(ValueError, "outside"):
                repair["reconcile"](source, source / "target")
            with self.assertRaises(FileNotFoundError):
                repair["reconcile"](source, root / "result")
            self.assertEqual(set(root.iterdir()), {source, target})

    def test_counts(self):
        """WHO: Listing maintainer.
        WHAT: Exercise missing and duplicate listings plus the ordinal rule.
        HOW: Vary one synthetic band and inspect its survivor.
        WHY: A mismatched removal must not be silently accepted.
        IN: Synthetic listings.
        OUT: Assertions on coverage and rank.
        EFFECTS: None.
        COST: Constant.
        EXAMPLES: A survivor with rank three receives rank one.
        """
        for copies in (0, 1, 2):
            rows = [{"slug": DELETED}] * copies + [{"slug": "keep", "rank": 3}]
            raw = json.dumps({"total": len(rows), "bands": [
                {"providers": rows, "count": len(rows)}]}).encode()
            if copies == 1:
                result = json.loads(repair["transform"]("_data/providers-developing.json", raw))
                self.assertEqual(result, {"total": 1, "bands": [
                    {"providers": [{"slug": "keep", "rank": 1}], "count": 1}]})
            else:
                with self.assertRaisesRegex(ValueError, "band coverage"):
                    repair["transform"]("_data/providers-developing.json", raw)

    def check_contents(self, source, candidate):
        """WHO: Catalogue reviewer.
        WHAT: Verify all surviving fields, order, totals and ranks.
        HOW: Check the alphabetical splice as bytes and compare decoded grouped records.
        WHY: Trusted output hashes alone could preserve a faulty repair.
        IN: Original and candidate directories.
        OUT: Assertions on eight files.
        EFFECTS: Read only.
        COST: Linear time with at most one pair of ranked listings in memory.
        EXAMPLES: Industrial keeps 999 displayed entries and 1779 total.
        """
        # Compare every byte outside the single seven-line record in this preview.
        index = "_data/providers.json"
        removed = []
        with (source / index).open("rb") as original, (candidate / index).open("rb") as revised:
            for number, line in enumerate(original, 1):
                if 3780 <= number <= 3786:
                    removed.append(line)
                elif line != revised.readline():
                    self.fail(f"unexpected alphabetical edit at original line {number}")
            self.assertEqual(revised.read(1), b"")
        self.assertEqual(json.loads(b"".join(removed).rstrip().removesuffix(b","))["slug"], DELETED)
        for suffix, total, shown in (("developing", 7640, 7640), ("country-china", 630, 630),
                                     ("industry-industrial", 1779, 999)):
            name = f"_data/providers-{suffix}.json"
            old = json.loads((source / name).read_bytes())
            new = json.loads((candidate / name).read_bytes())
            self.assertEqual(old["total"], total + 1)
            self.assertEqual(new["total"], total)
            self.assertEqual(sum(b["count"] for b in new["bands"]), total)
            if suffix != "developing":
                self.assertEqual((new["shown"], new["limit"]), (shown, 1000))
            rank = deleted = 0
            for before, after in zip(old["bands"], new["bands"], strict=True):
                old_rows = before.pop("providers")
                rows = iter(after.pop("providers"))
                for row in old_rows:
                    if row["slug"] == DELETED:
                        deleted += 1
                        continue
                    rank += 1
                    if next(rows, None) != dict(row, rank=rank):
                        self.fail(f"unexpected retained row in {suffix} at rank {rank}")
                self.assertIsNone(next(rows, None))
                change = int(before["band"] == "developing")
                self.assertEqual(before.pop("count"), after.pop("count") + change)
                if "shown" in before:
                    self.assertEqual(before.pop("shown"), len(old_rows))
                    self.assertEqual(after.pop("shown"), len(old_rows) - change)
                self.assertEqual(before, after)
            self.assertEqual((deleted, rank), (1, shown))
        for label, slug, total in (("countries", "china", 630), ("industries", "industrial", 1779)):
            path = f"_data/sections-{label}.json"
            cards = json.loads((source / path).read_bytes())
            card, = (entry for entry in cards if entry["slug"] == slug)
            card["count"] = total
            if slug == "china":
                card["by_tag"] = 611
                self.assertEqual(card["by_tag"] + card["by_hq"], total)
            self.assertEqual(cards, json.loads((candidate / path).read_bytes()))
            page = f"{label}/{slug}/index.html"
            updated = (candidate / page).read_bytes()
            token = f"{total} providers".encode()
            self.assertEqual(updated.count(token), 1)
            self.assertEqual(updated.replace(token, f"{total + 1} providers".encode()),
                             (source / page).read_bytes())

    @unittest.skipUnless(ROOT, "set PROVIDERS_PREVIEW_ROOT to the #21 checkout")
    def test_snapshot(self):
        """WHO: Release reviewer.
        WHAT: Verify repair, replay, refusal and the outstanding release hold.
        HOW: Compare digests and semantics, then mix and alter temporary files.
        WHY: A successful replay cannot recover a hidden record.
        IN: Explicit local checkout of the pinned review tree.
        OUT: Assertions on receipts, contents and refusal atomicity.
        EFFECTS: Read checkout and write isolated temporary directories.
        COST: Several linear scans of the eight files.
        EXAMPLES: A source row in the candidate causes a mixed-snapshot refusal.
        """
        source = Path(ROOT)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            output, replay = root / "output", root / "replay"
            first = repair["reconcile"](source, output)
            self.assertEqual(first["action"], "REPAIR")
            self.check_contents(source, output)
            second = repair["reconcile"](output, replay)
            self.assertEqual(second["action"], "UNCHANGED")
            for receipt in (first, second):
                self.assertEqual(receipt["release"], "HOLD")
                gap = receipt["industrial"]
                self.assertEqual((gap["status"], gap["missing_original_rank"]), ("HOLD", 1001))
                self.assertEqual((gap["shown"], gap["limit"], gap["total"]), (999, 1000, 1779))
                self.assertEqual(len(receipt["files"]), 8)
            for file, pins in first["files"].items():
                self.assertEqual(sha256((source / file).read_bytes()).hexdigest(), pins["input"])
                for directory in (output, replay):
                    self.assertEqual(sha256((directory / file).read_bytes()).hexdigest(), pins["output"])
                self.assertEqual(second["files"][file], {"input": pins["output"], "output": pins["output"]})
            # Use the final file to force a late refusal after staging the other seven.
            last = "industries/industrial/index.html"
            for raw, reason in (((source / last).read_bytes(), "mixed snapshot"), (b"bad", "input drift")):
                (replay / last).write_bytes(raw)
                with self.assertRaisesRegex(ValueError, reason):
                    repair["reconcile"](replay, root / "rejected")
                self.assertEqual(set(root.iterdir()), {output, replay})


if __name__ == "__main__":
    unittest.main()
