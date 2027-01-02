# Provider listing repair and rebuild check

[Preview 21](https://github.com/hsoliwal/providers/commit/c86146f49b3689ebe6f2fa51ad109f672f709347) retains one deleted provider in four indexes. Upstream changes [a7803e2](https://github.com/api-evangelist/providers/commit/a7803e2f2b28e4fd6802e29d948d96c5a9be6807), [208dca2](https://github.com/api-evangelist/providers/commit/208dca24dce46084db436e7f92d690108bd68cbd) and [4b201f5](https://github.com/api-evangelist/providers/commit/4b201f5f599e6744abbab3944fe6725ab3c7f1d2) record six intentional page removals. Restoring the pages would undo those decisions.

| View | Original observation | Isolated repair |
| --- | --- | --- |
| A–Z | One stale row in 0–9 | 66,737 retained |
| Developing | Stale rank 5,861 and gaps at 3,217 and 6,543 | 7,640 consecutive ranks |
| China | Stale rank 24 | 630 entries, 611 by tag and 19 by headquarters |
| Industrial | Stale rank 104 in the visible 1,000 | 1,779 total, 999 visible, one slot open |

The review recipe updates the four indexes, two cards and two page summaries. It uses the display-name grouping of build-listing.py and the rank-before-grouping convention of build-sections.py. Counts and ranks are recomputed without altering other provider fields or their order. Each input and output is pinned by SHA-256. Use a stable local checkout and a private temporary parent. A changed file, mixed input or existing destination causes refusal. The tool creates a separate directory without changing the checkout.

## Reproduce the observation

Use Python 3.10 or newer from the review branch. In a full clone the following shell commands derive the six slug arguments from the reviewed Git range.

~~~bash
old=e5ee56f3232b5dae3686fc6b7040a5c3c2ed589a
preview=c86146f49b3689ebe6f2fa51ad109f672f709347
set -- $(git diff --no-renames --diff-filter=D --name-only "$old" "$preview" -- _providers/ | sed -n 's|^_providers/\([a-zA-Z0-9_.-]*\)\.md$|\1|p')
test "$#" -eq 6 || exit 2
python3 -IB -Werror scripts/check_listings.py . "$@"
~~~

The expected exit status is 1. Each affected index reports one excluded row. Developing also reports a rank error. Run the next commands separately. Choose a temporary parent outside the source tree.

~~~bash
work=$(mktemp -d)
python3 -IB -Werror scripts/reconcile_listings.py . "$work/candidate"
python3 -IBO -Werror scripts/reconcile_listings.py "$work/candidate" "$work/replay"
diff -qr "$work/candidate" "$work/replay"
PROVIDERS_PREVIEW_ROOT=. python3 -IB -Werror scripts/test_reconcile_listings.py -v
PROVIDERS_PREVIEW_ROOT=. python3 -IBO -Werror scripts/test_reconcile_listings.py -v
python3 -IB -Werror scripts/check_listings.py "$work/candidate" "$@"
~~~

The last check must still exit 1 with only Industrial band_coverage outstanding. Reconciliation exit 0 means the isolated bytes were verified. It gives no permission to publish. The tests independently compare every retained row, counts and headings, and require late failures to leave no result directory. Without PROVIDERS_PREVIEW_ROOT the pinned checkout test is skipped.

## Before release

Rebuild from the full provider catalogue, scores, industry taxonomy, tags, repository data and reviewed delisting registry using build-providers.py, build-listing.py and build-sections.py. Verify all the input revisions. Those builders can continue with exclusions disabled if the registry file is missing. The available artifacts do not establish what caused the original stale output.

Run check_listings.py against the fresh output and the complete reviewed set of removed slugs. The check reports counts without printing removed records. It checks the four named views and corresponding summaries only. It cannot authenticate registry completeness, recover hidden ranks, or validate the rest of the site. Confirm the last eligible Industrial entry against the complete sorted membership. The original rank 1,001 is hidden by the display cap and cannot be guessed from another list. Recheck the full site, public contracts, history and independent CI before integration. Keep this work in draft until those checks finish.

## Verify the replacement identity

An apparent 1,000th row may be a copy of rank 999. The old checker accepted that substitution when the displayed counts and ranks also changed. The regression reproduces it in temporary storage and requires HOLD with duplicate_slug. The test restores the file before checking the remaining cases.

The checker now keeps a set of exact slugs for each view. It rejects repeated identifiers across alphabetical groups or rating bands in the same view and refuses leading or trailing whitespace. An entry may legitimately occur in several different views. Memory use grows with the number of distinct slugs in the largest view. A distinct slug by itself cannot establish eligibility or correct order. The complete source catalogue remains necessary.

## Check rank order, rating groups and link destinations

A distinct provider can still occupy the wrong rank. A regression test fills Industrial rank 1,000 in a temporary copy with a score of 99 and the wrong rating band. Earlier checks accepted that row despite the first visible provider scoring 81.6.

The checker now follows the sorting rule from both band_grouped generators. Higher scores come first, missing scores use the generator's sentinel of −1 and ties use the lowercased display name. The previous sort key carries across group boundaries. The checker compares each row's declared band with its containing group. It reports rating_order and rating_band separately. The external scoring rubric remains necessary to establish whether a score was assigned to the correct band.

An unchanged slug can also have the wrong link. For A–Z and Developing, a destination error means the entry's URL or type disagrees with the two address formats in build-listing.py. The repository fallback is valid only in A–Z. The country and industry rows use a different shape. The checker does not fetch any URLs.

These checks reject detectable inconsistencies in the generated output. Confirm the missing entry and its source eligibility through a complete rebuild before publication.

## Check alphabetical navigation

The A–Z check follows group_for and the per-group sort in build-listing.py. It strips the display name for navigation and lowercases the first character. Initials outside a–z go to 0-9, including punctuation and most non-Latin initials. The slug can begin with a different letter. Within each group the generator sorts by the full lowercased display name, including leading spaces. Equal keys are allowed.

The checker reports alphabetical_group for the wrong navigation key and alphabetical_order for an inversion within a group. Missing or blank display names make the input invalid. The regression moves Bravo under z and independently puts Amber before alpha. Each example preserves all four slugs and destinations. These checks cover the entries present in the file. Establishing completeness still requires the full source catalogue.
