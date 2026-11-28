# Prime Intel

Prime Intel helps a football shirt collector decide what to watch, how much to
bid, and what evidence supports that decision. The existing flow is
Transfermarkt player lists -> MatchWornShirt checks -> FastAPI dashboard.

## 1. Reliable data

- [x] Reject empty Romanian list refreshes and incomplete U19/U21/U23 refreshes
  before replacing the existing CSV.
- [x] Keep the 42 Romanian source pages in a standalone registry.
- [x] Reject scans of empty lists before contacting MWS or writing a report.
- [x] Stamp successful Transfermarkt exports with their extraction date and use
  the current year in the default youth ranking URLs.
- [x] Implement monthly archives under
  `backups/transfermarkt/monthly/YYYY-MM/` in the list refresh workflow.
  Workflow verification so far is local.
- [x] Persist each MWS run locally with the list version, start and finish times,
  products checked, matches, status, and any error. Preserve the latest
  successful report on failure.
- [x] Publish and verify GitHub archiving and MWS scans using four validated
  current-month exports. Run 46197780337 succeeded.
- [x] Schedule local Transfermarkt refreshes and scans while FastAPI is running.
- [x] Run Prime Intel in Docker Compose with persistent SQLite, player lists,
  outputs and archives. Verify the existing data survives container recreation.
- [ ] Hosted Transfermarkt extraction returned no rows. Use local extraction
  and the documented GitHub dispatch mode until the hosted extractor works.

Acceptance: a successful zero-match run, an empty input list, and an API
failure appear as distinct dashboard states. The date of the last successful
Transfermarkt extraction is separate from the last MWS scan.

## 2. Integrate the dashboard

- [x] Add Lists and Scans views to FastAPI using extraction dates and local run
  records. Both views share the Prime Intel navigation and visual style.
- [x] Integrate Today, Live Auctions, Auction Detail, and Compare at `/prime`. Deduplicate
  by MWS product and retain all applicable list labels.
- [x] Verify search, the Romanian group filter, auction detail, comparison
  selection, and Lists/Scans navigation in the browser. At 390 px the table
  scrolls within its container and the auction detail uses one column.
- [x] Verify price sorting and all three comparison slots, including the
  three-card layout at 390 px.

Acceptance: a completed scan updates the views without regenerating a static
snapshot, and the user can go from Today to an auction detail and comparison.

## 3. Build market history

- [x] Record live bid observations in local scan history, with source, time,
  currency and MWS product slug.
- [x] Confirm outcomes through the product detail response and record them
  separately from live bids with `confirm-auction-sales <slug>`.
- [x] Reconcile ended tracked auctions in batches with
  `reconcile-auction-sales` and expose confirmed sales in Prime Intel.
- [x] Reconcile ended auctions hourly while the local FastAPI server is running.
- [x] Show confirmed same-player comparables and the EUR sample size and median
  in the auction detail.
- [x] Filter those comparables by the shirt club and MWS provenance labels;
  show the closing-date range of the EUR sample.
- [x] Add a searchable archive and relevant comparables by player, club, and
  provenance. Show the sample size and time range for price estimates.
- [x] Compare monthly Transfermarkt snapshots to show arrivals, departures and
  changes in club or market value.

Acceptance: each price estimate can be traced to the underlying sales. A last
observed bid is identified separately from a confirmed final price.

## 4. Support buying decisions

- [x] Add a persistent auction watchlist and personal EUR limits.
- [x] Show in-app alerts when a watched auction closes within 24 hours and its
  latest price, observed within the last 24 hours, is within the personal limit.
- [x] Add an in-app daily digest from the latest available reports.
- [x] Estimate total cost from personal fee, shipping, and extra inputs. Show
  unknown costs explicitly and use complete estimates in budget decisions.
- [x] Rank watched opportunities by remaining budget, breaking ties by closing
  time. Explain the ranking with the estimated total and remaining budget.
- [x] Add a local collection inventory and monthly confirmed-market summaries.

Acceptance: a collector can identify a watched shirt within budget, understand
its ranking, and see when it closes.

## Next development slice

1. Review the quality of the market summaries as more auctions close.
2. Verify the first scheduled local refresh after the next month begins.
