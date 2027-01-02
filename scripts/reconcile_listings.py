#!/usr/bin/env python3
"""Produce eight reviewed replacements from the exact providers #21 preview.

Run this against an isolated checkout, with an absent output path outside that
checkout. Replaying the resulting directory verifies the fixed point. The tool
never fetches the network registry or changes a site. Publication stays on hold
until the complete catalogue can supply the next eligible Industrial entry.

Upstream intent: api-evangelist/providers@4b201f5f599e6744abbab3944fe6725ab3c7f1d2.
The existing generators remain authoritative for a full rebuild.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory


PREVIEW = "c86146f49b3689ebe6f2fa51ad109f672f709347"
DELISTED = "ngrok-free-dev"
# Each pair binds the original review bytes and the independently checked output.
PINS = {
    "_data/providers-country-china.json": (
        "62b8cbef940a15a52d130369e27efe2623df30b3ceab67e4b12a7d4b4f2b6516",
        "b3442d0b113e8c6bfe86b1ccef8ef555bd527d689c7e045a73c671bb6c3bc891",
    ),
    "_data/providers-developing.json": (
        "b02c22fbad17f0284d6cf11e7a4bcd40b9f0b8e2f9b019ef1f5642f935b6f3b2",
        "8b8217557fa173ad9624b2f6d3c62020659281b391e2559f8b57c04b77fbae85",
    ),
    "_data/providers-industry-industrial.json": (
        "83006169c21f6c699192816644f06f7d68774b33064c7e6ab6725b4552d32fcd",
        "4db0fd4cf2a335c190d05773e4c0b933bec9c35402e2b165997f92be82f91c84",
    ),
    "_data/providers.json": (
        "b547b2a64aa4fae6ec7a2479e52da4fb7670aeddab69b5108ff1cf377f690688",
        "32a3a822a5dabafee8906cd4f8d490dc787d4c111f1eb5ea237b0cbe28040441",
    ),
    "_data/sections-countries.json": (
        "38e5785cdd6511673470f216a735c9fac6f6b411f58272a818415abd08487bf5",
        "eaded736f0c95450441ff80e4b08fb8b6c87147c2484a4c33cade3c8e097618a",
    ),
    "_data/sections-industries.json": (
        "267dc612540db5ea70fdaa837bb776c1d85c40745e4bfeab93e233e17cc2aa64",
        "764d4578cc00b01ec37c16c0da17934462bbb73deff961cbaae8b3e71ab98e88",
    ),
    "countries/china/index.html": (
        "6269c59f9fa7cc3bfedd88fe030ecbe59c0fd0c971ca1bf1e7d38fe4e0b018ed",
        "9116516d47f3e80c12ba0d1b86f0c02bc936064a6e23fe2736123499205e3eea",
    ),
    "industries/industrial/index.html": (
        "e79d26846e9f444ae6a5419c5d02745c48d13f292a162755993f9fd11bcef444",
        "21329340c6eeb4ae686bcce55451fd48fdd82b519217d0720cd664599bc302f2",
    ),
}


def transform(path, raw):
    """WHO: Providers catalogue maintainer.
    WHAT: Remove exactly one stale listing per index and reconcile its dependants.
    HOW: Apply the checked-in generators' ordering, count, grouping and formatting rules.
    WHY: Deleting a detail page leaves its generated listings visible.
    IN: One named, byte-pinned file from the review tree.
    OUT: UTF-8 replacement bytes, preserving every other record in source order.
    EFFECTS: No external effects.
    COST: One decoder and encoder pass per file, with linear working space.
    EXAMPLES: A capped inventory of 1000 loses one row without inventing its successor.
    """
    if path.endswith(".html"):
        old, new = (631, 630) if path.startswith("countries/") else (1780, 1779)
        prefix = f'summary: "{old} providers'.encode()
        if raw.count(prefix) != 1:
            raise ValueError("summary mismatch")
        return raw.replace(prefix, f'summary: "{new} providers'.encode())

    data = json.loads(raw)
    alphabetical = path == "_data/providers.json"
    if alphabetical:
        # scripts/build-listing.py group_for uses the display name, not the slug.
        group = data["0-9"]
        data["0-9"] = [entry for entry in group if entry["slug"] != DELISTED]
        if len(group) - len(data["0-9"]) != 1:
            raise ValueError("alphabetical coverage")
    elif path.startswith("_data/sections-"):
        target = "china" if path.endswith("countries.json") else "industrial"
        card, = [entry for entry in data if entry["slug"] == target]
        card["count"] -= 1
        if target == "china":
            # scripts/build-sections.py gives the tag precedence over HQ.
            card["by_tag"] -= 1
    else:
        # Both band_grouped generators rank before grouping. These exact snapshots
        # already follow that order, but Developing had gaps at 3217 and 6543.
        rank = removed = 0
        for band in data["bands"]:
            members = band["providers"]
            keep = [entry for entry in members if entry["slug"] != DELISTED]
            removed_here = len(members) - len(keep)
            removed += removed_here
            band["count"] -= removed_here
            band["providers"] = keep
            if "shown" in band:
                band["shown"] = len(keep)
            for entry in keep:
                rank += 1
                entry["rank"] = rank
        if removed != 1:
            raise ValueError("band coverage")
        data["total"] -= removed
        if "shown" in data:
            data["shown"] = rank
    return json.dumps(data, ensure_ascii=False, sort_keys=alphabetical, indent=1).encode()


def reconcile(source, destination):
    """WHO: Offline review coordinator.
    WHAT: Verify all input identities and stage a complete review directory.
    HOW: Check each preimage and candidate against pinned digests before the serial join.
    WHY: Mixed or drifted inputs cannot support a reproducible repair.
    IN: Snapshot directory and absent sibling or unrelated output directory.
    OUT: Receipt of input and output digests, disposition and open coverage.
    EFFECTS: Write only to temporary storage and publish a fresh directory.
    COST: Linear in the eight files, holding one parsed document at a time.
    EXAMPLES: Replaying an intact candidate produces identical files.
    """
    source = source.resolve(strict=True)
    if destination.is_symlink() or destination.exists():
        raise ValueError("output already exists")
    destination = destination.parent.resolve(strict=True) / destination.name
    if destination == source or source in destination.parents or not destination.name:
        raise ValueError("output must be outside the source tree")

    files, modes = {}, set()
    with TemporaryDirectory(dir=destination.parent) as scratch:
        stage = Path(scratch) / "candidate"
        for path, (before, after) in PINS.items():
            original = source / path
            if original.resolve(strict=True) != original or not original.is_file():
                raise ValueError("expected regular input")
            if original.stat().st_size > 52_000_000:
                raise ValueError("size limit")
            raw = original.read_bytes()
            observed = sha256(raw).hexdigest()
            if observed not in (before, after):
                raise ValueError(f"input drift in {path}")
            modes.add("REPAIR" if observed == before else "UNCHANGED")
            if len(modes) != 1:
                raise ValueError("mixed snapshot")
            result = transform(path, raw) if observed == before else raw
            if sha256(result).hexdigest() != after or DELISTED.encode() in result:
                raise ValueError(f"output drift in {path}")
            output = stage / path
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(result)
            files[path] = {"input": observed, "output": after}
        for path, pair in files.items():
            if (sha256((source / path).read_bytes()).hexdigest() != pair["input"]
                    or sha256((stage / path).read_bytes()).hexdigest() != pair["output"]):
                raise ValueError("snapshot changed before join")
        if destination.is_symlink() or destination.exists():
            raise ValueError("output appeared during review")
        stage.rename(destination)

    return {"preview": PREVIEW, "action": modes.pop(), "files": files, "release": "HOLD",
            "industrial": {"total": 1779, "shown": 999, "limit": 1000,
                           "missing_original_rank": 1001, "status": "HOLD",
                           "reason": "Rebuild from the full catalogue to fill the last slot."}}


def main():
    """WHO: Command-line reviewer.
    WHAT: Request the isolated correction and report the outcome.
    HOW: Parse two paths and print one bounded JSON result.
    WHY: Automation should distinguish completed replay from release eligibility.
    IN: Source and destination arguments.
    OUT: Zero for a verified candidate, nonzero on refusal.
    EFFECTS: Invoke the file coordinator and write a redacted outcome.
    COST: A single bounded replay.
    EXAMPLES: python3 -IB scripts/reconcile_listings.py snapshot candidate
    """
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("destination", type=Path)
    args = cli.parse_args()
    try:
        result = reconcile(args.source, args.destination)
    except (ValueError, OSError, RuntimeError) as exc:
        print(json.dumps({"action": "REFUSED", "release": "HOLD",
                          "reason": str(exc) if type(exc) is ValueError else type(exc).__name__}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
