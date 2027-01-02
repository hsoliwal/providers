"""Run with PROVIDERS_PREVIEW_ROOT set to the #21 checkout to include full replay."""
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest


repair = runpy.run_path(str(Path(__file__).with_name("reconcile_listings.py")))
checker = runpy.run_path(str(Path(__file__).with_name("check_listings.py")))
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
        inspect = checker["inspect_index"]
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

    def test_slug_identity(self):
        """WHO: Listing reviewer.
        WHAT: Verify exact identity across groups and at the display limit.
        HOW: Compare a complete synthetic list with the same list after replacing the last slug.
        WHY: A unique rank does not guarantee a distinct provider.
        IN: Inline alphabetical and capped fixtures.
        OUT: Assertions on duplicate detection and complete coverage.
        EFFECTS: No file changes.
        COST: A fixed thousand-row fixture.
        EXAMPLES: One repeated slug in another band fails even when the ranks are consecutive.
        """
        inspect = checker["inspect_index"]
        name = "providers-industry-industrial"
        rows = [dict(slug=f"p{i}", rank=i) for i in range(1, 1001)]
        data = dict(total=1779, limit=1000, shown=1000, bands=[
            dict(count=999, shown=999, providers=rows[:-1]),
            dict(count=780, shown=1, providers=rows[-1:]),
        ])
        alpha = {"A": [rows[0]], "Z": [rows[-1]]}
        for view, fixture in ((name, data), ("providers", alpha)):
            self.assertEqual(inspect(view, fixture, {DELETED})["errors"], [])
        rows[-1]["slug"] = rows[0]["slug"]
        for view, fixture in ((name, data), ("providers", alpha)):
            with self.subTest(view=view):
                self.assertEqual(inspect(view, fixture, {DELETED})["errors"], ["duplicate_slug"])
        # A duplicate exclusion still counts each visible occurrence.
        result = inspect("providers", alpha, {rows[0]["slug"]})
        self.assertEqual(result["excluded_rows"], 2)
        self.assertEqual(result["errors"], ["duplicate_slug", "removed"])

    def test_invalid_spacing(self):
        """WHO: Listing reviewer.
        WHAT: Reject leading or trailing whitespace in a provider identifier.
        HOW: Submit malformed identifiers to alphabetical and ranked views.
        WHY: A padded slug would evade exact exclusion checks.
        IN: Inline one-row fixtures.
        OUT: Assertions on the existing malformed input boundary.
        EFFECTS: No file changes.
        COST: Constant.
        EXAMPLES: A leading space fails validation before lookup.
        """
        inspect = checker["inspect_index"]
        for case, slug in enumerate((" " + DELETED, DELETED + " ", "\t" + DELETED, DELETED + "\u00a0")):
            rows = [dict(slug=slug, rank=1)]
            data = dict(total=1, bands=[dict(count=1, providers=rows)])
            for view, fixture in (("providers-developing", data), ("providers", {"A": rows})):
                with self.subTest(view=view, case=case), self.assertRaisesRegex(ValueError, "invalid slug"):
                    inspect(view, fixture, {DELETED})

    def check_cloned_slot(self, candidate):
        """WHO: Rebuild reviewer.
        WHAT: Verify that copying row 999 into the final Industrial slot cannot clear the hold.
        HOW: Modify only the temporary replay after digest verification and run the full check.
        WHY: Row counts, cards and consecutive ranks alone miss this error.
        IN: Private directory with the eight replayed files.
        OUT: Assertions on the scoped outcome and reason.
        EFFECTS: Rewrite one temporary file and restore it before returning.
        COST: One complete check plus one Industrial file.
        EXAMPLES: A clone with rank 1000 leaves the candidate on hold.
        """
        name = "providers-industry-industrial"
        path = candidate / "_data" / (name + ".json")
        original = path.read_bytes()
        data = json.loads(original)
        band, = [b for b in data["bands"] if b["providers"] and b["providers"][-1]["rank"] == 999]
        band["providers"].append(dict(band["providers"][-1], rank=1000))
        band["shown"] += 1
        data["shown"] += 1
        try:
            path.write_bytes(json.dumps(data).encode())
            report = checker["check"](candidate, {DELETED})
            # Unique and consecutive is insufficient. This row outranks the
            # leader and carries a different band from its container.
            band["providers"][-1].update(slug="synthetic-test-only-1000", score=99, band="exemplar")
            path.write_bytes(json.dumps(data).encode())
            drift = checker["check"](candidate, {DELETED})
        finally:
            path.write_bytes(original)
        self.assertEqual(report["scope"], "HOLD")
        self.assertEqual(report["indexes"][name]["errors"], ["duplicate_slug"])
        self.assertEqual(report["indexes"][name]["visible"], 1000)
        self.assertEqual(drift["scope"], "HOLD")
        self.assertEqual(drift["indexes"][name]["errors"], ["rating_band", "rating_order"])

    def test_alphabetical(self):
        """WHO: Catalogue reviewer.
        WHAT: Distinguish browse group selection from ordering by untrimmed name.
        HOW: Test equal keys, non-ASCII names, leading spaces and changing groups against the generator contract.
        WHY: Sorting by stripped names or using the slug would change browse-page membership.
        IN: Small inline display-name examples.
        OUT: Assertions on group selection, ordering and malformed input.
        EFFECTS: No file changes.
        COST: A fixed number of short examples.
        EXAMPLES: A leading space counts for sorting and is stripped for navigation.
        """
        check = checker["alphabetical_errors"]
        sample = {"0-9": ["&AI", "4Go", "Éclair", "東京"],
                  "a": [" Azur", "a", "Alpha", "ALPHA"],
                  "b": ["Bravo"]}
        view = {key: [dict(name=name, slug=f"row-{key}-{i}") for i, name in enumerate(values)]
                for key, values in sample.items()}
        self.assertEqual(check(view), set())
        self.assertEqual(check({"A": [dict(name="Alpha")]}), {"alphabetical_group"})
        self.assertEqual(check({"0-9": [dict(name="Zulu")]}), {"alphabetical_group"})
        self.assertEqual(check({"a": [dict(name="azur"), dict(name=" Alpha")]}), {"alphabetical_order"})
        self.assertEqual(check({"a": [dict(name="Zulu"), dict(name="Beta")]}),
                         {"alphabetical_group", "alphabetical_order"})
        for value in (None, True, 1, "", "  "):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "invalid display name"):
                check({"a": [dict(name=value)]})

    def test_generated_ranking(self):
        """WHO: Catalogue test runner.
        WHAT: Check sort keys, grouping and malformed rating fields in a small complete rebuild.
        HOW: Use one positive fixture then vary exactly one displayed field per case.
        WHY: The count and ordinal checks cannot identify these errors alone.
        IN: Four generated views, two cards and two summaries built in temporary storage.
        OUT: Assertions on accepted ties, unrated rows and refused drift.
        EFFECTS: Temporary files only.
        COST: A fixed number of small rebuild checks.
        EXAMPLES: A higher score hidden at a band boundary keeps the view on hold.
        """
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "_data"
            data.mkdir()
            first = dict(slug="p1", rank=1, name="alpha", score=43, band="developing")
            second = dict(slug="p2", rank=2, name="Bravo", score=43, band="developing")
            last = dict(slug="p3", rank=3, name="Cedar")
            for row in (first, second):
                row.update(type="API Provider", url=f'https://providers.apis.io/providers/{row["slug"]}/')
            last.update(type="Repository", url="https://github.com/api-evangelist/p3")
            head = dict(count=2, band="developing", providers=[first, second])
            tail = dict(count=1, band="unrated", providers=[last], shown=1)
            amber = dict(first, slug="p4", name="Amber", url="https://providers.apis.io/providers/p4/")
            (data / "providers.json").write_text(json.dumps({"a": [first, amber], "b": [second], "c": [last]}))
            (data / "providers-developing.json").write_text(json.dumps(dict(total=2, bands=[head])))
            section = dict(total=3, shown=3, limit=1000, bands=[dict(head, shown=2), tail])
            for group, key, view in (("countries", "china", "providers-country-china"),
                                     ("industries", "industrial", "providers-industry-industrial")):
                (data / (view + ".json")).write_text(json.dumps(section))
                card = dict(slug=key, count=3, by_tag=2, by_hq=1)
                (data / ("sections-" + group + ".json")).write_text(json.dumps([card]))
                target = root / group / key / "index.html"
                target.parent.mkdir(parents=True)
                target.write_text(f'summary: "3 providers in the test"\ndata_key: "{view}"\n')
            check = checker["check"]
            self.assertEqual(check(root, {DELETED})["scope"], "CONSISTENT")
            # Keep every slug and destination intact. Moving a row must
            # still be visible to the complete release check.
            alpha = data / "providers.json"
            pristine = alpha.read_bytes()
            for listing, reason in (({"a": [first, amber], "z": [second], "c": [last]}, "alphabetical_group"),
                                    ({"a": [amber, first], "b": [second], "c": [last]}, "alphabetical_order")):
                with self.subTest(reason=reason):
                    alpha.write_text(json.dumps(listing))
                    report = check(root, {DELETED})
                    self.assertEqual(report["scope"], "HOLD")
                    self.assertEqual(report["indexes"]["providers"]["errors"], [reason])
            alpha.write_bytes(pristine)
            for index in ("providers", "providers-developing"):
                doc = data / (index + ".json")
                pristine = doc.read_bytes()
                for field, value in (("url", f"https://providers.apis.io/providers/{DELETED}/"),
                                     ("type", "Repository"), ("type", "unknown"), ("url", None)):
                    with self.subTest(index=index, field=field, value=value):
                        listing = json.loads(pristine)
                        row = listing["a"][0] if index == "providers" else listing["bands"][0]["providers"][0]
                        row[field] = value
                        doc.write_text(json.dumps(listing))
                        report = check(root, {DELETED})
                        self.assertEqual(report["scope"], "HOLD")
                        self.assertEqual(report["indexes"][index]["errors"], ["destination"])
                doc.write_bytes(pristine)
            name = "providers-industry-industrial"
            path = data / (name + ".json")
            for row, field, value, error in ((second, "name", "Aardvark", "rating_order"),
                                             (second, "score", 44, "rating_order"),
                                             (last, "score", 99, "rating_order"),
                                             (second, "band", "strong", "rating_band")):
                with self.subTest(field=field, value=value):
                    previous = row.copy()
                    row[field] = value
                    path.write_text(json.dumps(section))
                    row.clear()
                    row.update(previous)
                    report = check(root, {DELETED})
                    self.assertEqual(report["scope"], "HOLD")
                    self.assertEqual(report["indexes"][name]["errors"], [error])
            for invalid in (True, "0", None, float("nan"), float("inf")):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    second["score"] = invalid
                    path.write_text(json.dumps(section))
                    check(root, {DELETED})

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
            self.check_cloned_slot(replay)
            # Use the final file to force a late refusal after staging the other seven.
            last = "industries/industrial/index.html"
            for raw, reason in (((source / last).read_bytes(), "mixed snapshot"), (b"bad", "input drift")):
                (replay / last).write_bytes(raw)
                with self.assertRaisesRegex(ValueError, reason):
                    repair["reconcile"](replay, root / "rejected")
                self.assertEqual(set(root.iterdir()), {output, replay})


if __name__ == "__main__":
    unittest.main()
