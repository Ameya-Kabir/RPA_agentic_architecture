# Intake notes: Demo_Seedbank_Arrivals

Inputs: the BRD and three HTML captures of the depot console (sign-in page, arrivals work pane, parcel detail
pane) in `01-Resources/raw/` (git-ignored in a real project; they hold recorded data). Nothing recorded is kept here.

## Sources

| Input | Kind | Used for |
|---|---|---|
| BRD_Seedbank_Arrivals.md | brd | process, rules, run environment |
| console_signin.html | html | `MOD_depot_sign_in` locators |
| console_arrivals_work.html | html | `MOD_arrivals_search` locators, the list and row link of `MOD_parcel_check` |
| console_parcel_detail.html | html | `MOD_parcel_check` detail locators (nested pane twDetail) |

## Fixture pages

The owner sanitized the three captures and replaced every recorded value with an invented `sample_…` value, one page
per module, saved as `01-Resources/sanitized/<module_id>.html`:

- `MOD_depot_sign_in.html`: sign-in form and the navigation pane twNav;
- `MOD_arrivals_search.html`: twNav and the work pane twWork (Depot list, Find parcels, loading banner, 3 rows after
  the search);
- `MOD_parcel_check.html`: twWork with the 3-row arrivals list (row links `data-parcel` = `sample_parcel_ref`,
  `sample_parcel_ref_2`, `sample_parcel_ref_3`) and the nested detail pane twDetail (grade `sample_grade_b`; Mark
  received turns the state badge to Received after 300 ms).

These are the captured HTML that af-test's `make_fixtures.py` copies to
`03-Implementation/java-selenium/src/test/resources/fixtures/<module_id>.html` instead of synthesizing a page.

## Process facts

- Frames: twNav (navigation), twWork (work pane), twDetail inside twWork (parcel detail).
- The sign-in rejected message and the no-parcels note appear only in those situations, so they are not in the
  fixture pages (the BRD names them; their ids come from the console's help page).
