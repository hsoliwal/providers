"""Check four generated views and their cards after a provider removal.

The caller supplies the removed slugs from its independently reviewed inputs.
A clean observation covers this scope only. No publishing is performed.
"""
import argparse
import json
from pathlib import Path


def inspect_index(name, data, removed):
    """WHO: Listing maintainer.
    WHAT: Check one alphabetical or ranked index for stale rows and coverage gaps.
    HOW: Inspect unique unpadded slugs across groups, then compare totals, lengths and ordinal positions.
    WHY: Repeating an earlier row under a new rank can hide an unfilled slot.
    IN: Listing identifier, decoded index and excluded slug set.
    OUT: Bounded counts and reason codes or ValueError for a malformed slug.
    EFFECTS: No mutation.
    COST: Linear time and one set of distinct slugs per index.
    EXAMPLES: A repeated slug under a new rank keeps the listing on hold.
    """
    errors = set()
    # Identity is local to one index, even when its entries span several groups.
    seen = set()
    hits = visible = 0
    ranked = name != "providers"
    if ranked:
        bands = data["bands"]
        total = data["total"]
        if type(total) is not int or total < 0 or not isinstance(bands, list) or not bands:
            raise ValueError("invalid band container")
        limited = name != "providers-developing"
        if limited and (type(data["limit"]) is not int or data["limit"] != 1000):
            errors.add("limit")
        if sum(b["count"] for b in bands) != total:
            errors.add("total")
    else:
        if not isinstance(data, dict) or not data:
            raise ValueError("invalid alphabetical container")
        bands = ({"providers": rows} for rows in data.values())
    for band in bands:
        rows = band["providers"]
        if type(rows) is not list:
            raise ValueError("invalid row list")
        if ranked:
            count = band["count"]
            if type(count) is not int or count < 0:
                raise ValueError("invalid band count")
            expected = min(count, max(0, 1000-visible)) if limited else count
            if len(rows) != expected:
                errors.add("band_coverage")
            if limited and (type(band["shown"]) is not int or band["shown"] != len(rows)):
                errors.add("band_shown")
        for row in rows:
            slug = row["slug"]
            if type(slug) is not str or not slug or slug != slug.strip():
                raise ValueError("invalid slug")
            if slug in seen:
                errors.add("duplicate_slug")
            seen.add(slug)
            hits += slug in removed
            visible += 1
            if ranked and (type(row["rank"]) is not int or row["rank"] != visible):
                errors.add("rank")
    if not ranked:
        total = visible
    elif limited and (type(data["shown"]) is not int or data["shown"] != visible):
        errors.add("shown")
    if hits:
        errors.add("removed")
    if not visible:
        errors.add("empty")
    return dict(total=total, visible=visible, excluded_rows=hits, errors=sorted(errors))



def check(root, removed):
    """WHO: Rebuild reviewer.
    WHAT: Check the four affected indexes, cards and front matter.
    HOW: Read one file at a time and recompute the relevant cross-file invariants.
    WHY: A generator can fix one view and leave another stale.
    IN: Checkout root and a nonempty set of removed slugs.
    OUT: Scoped consistency report.
    EFFECTS: Read the generated files.
    COST: One sequential scan and one decoded index in memory.
    EXAMPLES: An excluded row in any one index keeps the scope on hold.
    """
    if not removed or any(not s.strip() or s != s.strip() for s in removed):
        raise ValueError("expected explicit slugs")
    data = root / "_data"
    indexes = {}
    for name in ("providers", "providers-developing", "providers-country-china", "providers-industry-industrial"):
        indexes[name] = inspect_index(name, json.loads((data / (name+".json")).read_bytes()), removed)
    for group, key, name in (("countries", "china", "providers-country-china"),
                             ("industries", "industrial", "providers-industry-industrial")):
        item = indexes[name]
        cards = json.loads((data / ("sections-"+group+".json")).read_bytes())
        card, = [r for r in cards if r["slug"] == key]
        if type(card["count"]) is not int or card["count"] != item["total"]:
            item["errors"].append("card")
        if key == "china" and card["by_tag"] + card["by_hq"] != item["total"]:
            item["errors"].append("breakdown")
        page = (root / group / key / "index.html").read_text(encoding="utf-8")
        lines = page.splitlines()
        summaries = [line for line in lines if line.startswith("summary:")]
        if len(summaries) != 1 or not summaries[0].startswith(f'summary: "{item["total"]} providers '):
            item["errors"].append("summary")
        if lines.count(f'data_key: "{name}"') != 1:
            item["errors"].append("data_key")
    return dict(scope="HOLD" if any(i["errors"] for i in indexes.values()) else "CONSISTENT",
                indexes=indexes, excluded_slugs=len(removed))



def main():
    """WHO: Command-line operator.
    WHAT: Return a machine-readable rebuild check.
    HOW: Parse a root and explicit slugs and fail on incomplete input.
    WHY: Publication decisions need explicit local evidence.
    IN: Site tree and removed slug arguments.
    OUT: One JSON line and an exit status.
    EFFECTS: Print counts and reason codes.
    COST: One check of eight generated files.
    EXAMPLES: python3 -IB scripts/check_listings.py . removed-slug
    """
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("removed", nargs="+")
    args = cli.parse_args()
    try:
        result = check(args.root, set(args.removed))
    except (ValueError, KeyError, OSError, TypeError, RecursionError) as exc:
        result = dict(scope="HOLD", reason="invalid_input", error=type(exc).__name__)
    print(json.dumps(result, sort_keys=True))
    return int(result["scope"] != "CONSISTENT")


if __name__ == "__main__":
    raise SystemExit(main())
