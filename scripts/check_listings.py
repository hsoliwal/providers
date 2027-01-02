"""Check four generated views and their cards after a provider removal.

The caller supplies the removed slugs from its independently reviewed inputs.
A clean observation covers this scope only. No publishing is performed.
"""
import argparse
import json
import math
import string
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


def alphabetical_errors(view):
    """WHO: Alphabetical listing reviewer.
    WHAT: Check display names against the A–Z navigation keys and local ordering.
    HOW: Derive each key from the first stripped character and compare adjacent lowercased names.
    WHY: A valid slug and destination can still appear on the wrong page or out of sequence.
    IN: Decoded providers.json after structural checks.
    OUT: Distinct reason codes, or ValueError for an invalid display name.
    EFFECTS: No writes.
    COST: Linear in name bytes with one preceding sort key.
    EXAMPLES: A display name beginning with a digit belongs to 0-9 even if its slug starts with a letter.
    """
    errors = set()
    for group, rows in view.items():
        previous = None
        for row in rows:
            name = row.get("name")
            if type(name) is not str or not name.strip():
                raise ValueError("invalid display name")
            # build-listing.py group_for strips for navigation only.
            initial = name.strip()[0].lower()
            expected = initial if initial in string.ascii_lowercase else "0-9"
            if group != expected:
                errors.add("alphabetical_group")
            key = name.lower()
            if previous is not None and key < previous:
                errors.add("alphabetical_order")
            previous = key
    return errors


def rating_errors(data):
    """WHO: Rebuild reviewer.
    WHAT: Check rank order and band placement on a decoded generated listing.
    HOW: Compare the generators' adjacent score and name keys across band boundaries.
    WHY: A unique slug and a consecutive rank can still describe a misplaced provider.
    IN: A structurally checked rated view containing generator fields.
    OUT: Distinct reason codes or a malformed-input error.
    EFFECTS: No writes.
    COST: One linear pass with one previous sort key.
    EXAMPLES: An entry scoring 99 after a 7.8 at rank 999 must fail.
    """
    errors = set()
    previous = None
    for band in data["bands"]:
        group = band["band"]
        if type(group) is not str or not group:
            raise ValueError("invalid rating band")
        for row in band["providers"]:
            if row.get("band", "unrated") != group:
                errors.add("rating_band")
            # Both band_grouped generators rank before grouping. Keep the
            # preceding sort key across band boundaries, including ties.
            score, name = row.get("score", -1), row["name"]
            if type(name) is not str or type(score) not in (int, float) or (
                    type(score) is float and not math.isfinite(score)):
                raise ValueError("invalid rating sort key")
            key = (-score, name.lower())
            if previous is not None and key < previous:
                errors.add("rating_order")
            previous = key
    return errors


def link_errors(name, view):
    """WHO: Listing checker.
    WHAT: Bind each visible destination to its slug and entry type.
    HOW: Compare the exact provider and repository URL forms from build-listing.py.
    WHY: A retained slug can otherwise link to a removed provider.
    IN: An alphabetical or Developing listing with validated slugs.
    OUT: A set of bounded reason codes.
    EFFECTS: No requests and no writes.
    COST: Linear time and constant extra space.
    EXAMPLES: The provider URL for an unrelated slug fails even if its own rank is valid.
    """
    groups = view.values() if name == "providers" else (g["providers"] for g in view["bands"])
    for rows in groups:
        for row in rows:
            slug = row["slug"]
            if row.get("type") == "API Provider":
                expected = f"https://providers.apis.io/providers/{slug}/"
            elif name == "providers" and row.get("type") == "Repository":
                expected = f"https://github.com/api-evangelist/{slug}"
            else:
                return {"destination"}
            if row.get("url") != expected:
                return {"destination"}
    return set()


def check(root, removed):
    """WHO: Rebuild reviewer.
    WHAT: Check the four affected indexes, cards and front matter.
    HOW: Read one file at a time and recompute the relevant cross-file invariants.
    WHY: A generator can fix one view and leave another stale.
    IN: Checkout root and a nonempty set of removed slugs.
    OUT: Scoped consistency report.
    EFFECTS: Read the generated files.
    COST: Linear time, one decoded index and its set of visible slugs in memory.
    EXAMPLES: An excluded row in any one index keeps the scope on hold.
    """
    if not removed or any(not s.strip() or s != s.strip() for s in removed):
        raise ValueError("expected explicit slugs")
    data = root / "_data"
    indexes = {}
    for name in ("providers", "providers-developing", "providers-country-china", "providers-industry-industrial"):
        view = json.loads((data / (name+".json")).read_bytes())
        item = inspect_index(name, view, removed)
        errors = set(item["errors"])
        if name == "providers":
            errors.update(alphabetical_errors(view))
        else:
            errors.update(rating_errors(view))
        if name in ("providers", "providers-developing"):
            errors.update(link_errors(name, view))
        item["errors"] = sorted(errors)
        indexes[name] = item
        del view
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
