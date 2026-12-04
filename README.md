# LA 311 Sanitation Requests 2024 — Illegal Dumping Service Analysis

**Question.** Where does the backlog of waste-collection requests in Los Angeles build up, and what should the city tackle first?

**Answer.** The backlog is not a speed problem. Requests that are closed take a median of **2.24 days**, but illegal-dumping reports that enter *Pending* tend to stay there: **83.9%** of the illegal-dumping requests still open in July 2025 are in *Pending*, and the open backlog grew from **901 to 7,587** over 2024. It is concentrated in one council district (**12.4%** unresolved vs **2.6%** in the best one). The first step is a weekly review of *Pending* requests older than 14 days, starting with District 3; full findings and caveats are in [findings.md](findings.md).

**Data.** MyLA311 Service Request Data 2024 (City of Los Angeles open data), 1,442,297 requests created 1 Jan – 31 Dec 2024, status as of 18 Jul 2025.
Downloaded from the Hack for LA mirror: https://huggingface.co/datasets/311-data/2024 (`2024.parquet`, GPL-3.0).
The official portal (data.lacity.org) was not reachable from Vietnam (HTTP 403), so the mirror was used.

**Dashboard.** A 3-page Power BI report built on the same data: [PDF export](powerbi/la311-sanitation.pdf) · [how it is built](#power-bi-dashboard).

![Power BI overview page](powerbi/dashboard/1_overview.png)

**Scope.** LASAN waste-collection request types: Bulky Items, Illegal Dumping Pickup, Metal/Household Appliances, Electronic Waste — 947,425 requests. Deep dive on **Illegal Dumping Pickup** (114,263 requests), the complaint-driven type; the other three are scheduled pickups used as a benchmark.

## Files
| File | What it is |
|---|---|
| `queries.sql` | All SQL (DuckDB). Each `-- name:` block is one question |
| `run_analysis.py` | Runs every query, saves `results/*.csv`, draws `charts/*.png`, writes `findings.json` |
| `results/` | One CSV per query — every number in `findings.md` comes from these |
| `charts/` | Weekly intake vs. closures + backlog; unresolved share by council district; weekday pattern |
| `findings.md` | Insights, recommendations and caveats |
| `powerbi/` | Power BI project (`.pbip`: report in PBIR JSON, model in TMDL), data-prep script, PDF export and page images |

## Power BI dashboard

| Page | Message | What is on it |
|---|---|---|
| Overview | Illegal dumping is the request type that gets stuck | Request-type slicer, 4 KPI cards (requests, % unresolved, median days to close, % closed within 3 days), weekly open backlog, % unresolved by type |
| Districts | District 3 leaves 12.4% of dumping reports unresolved | % unresolved by council district and a detail table, filtered to Illegal Dumping Pickup |
| Operations | Weekend dumping lands on Monday; phone reports wait longer | Requests by weekday, weekly intake vs closed, share and median days to close for the 3 main channels |

![Districts page](powerbi/dashboard/2_districts.png)
![Operations page](powerbi/dashboard/3_operations.png)

**Model.** Two tables loaded from CSV: `Requests` (one row per request) and `Weekly` (intake, closures and open backlog per week and request type, pre-computed in SQL because a running backlog is awkward in DAX). Eleven DAX measures live in a `_Measures` table, for example:

```DAX
% Unresolved = DIVIDE ( [Unresolved], [Total Requests] )
Median Days to Close = CALCULATE ( MEDIAN ( Requests[DaysToClose] ), Requests[Status] = "Closed" )
% of Requests = DIVIDE ( [Total Requests], CALCULATE ( [Total Requests], REMOVEFILTERS ( Requests[Channel] ) ) )
```

**Check.** With Illegal Dumping Pickup selected, the cards show 114,263 requests, 5.5% unresolved and 2.24 median days, the same as the SQL results.

**Open it yourself.**
1. Run `cd powerbi && python make_powerbi_data.py ../2024.parquet` (needs `duckdb`). This writes `la311_requests_2024.csv` (94 MB, not committed) and `la311_weekly_backlog_2024.csv`.
2. Open `powerbi/la311-sanitation.pbip` in Power BI Desktop.
3. In Power Query, point both CSV sources to your folder; they currently use an absolute Windows path.

## Reproduce
```bash
pip install duckdb pandas matplotlib
python run_analysis.py --data ../2024.parquet
```
Runs in a few seconds on a laptop (DuckDB reads the parquet file directly).

## Method notes
- *Resolved* = has a `ClosedDate` (includes cancelled requests). *Unresolved* = no `ClosedDate` at the snapshot.
- Days to close = `ClosedDate − CreatedDate`, computed on `Status = 'Closed'` only.
- Weekly backlog = requests created before the end of the week and not closed by then (full Mon–Sun weeks).
- Data-quality checks (`results/data_quality.csv`): 0 duplicate request numbers, 0 closed-before-created, 102 in-scope rows marked Closed without a closed date.

## Verification
All 30 headline figures in `findings.md` were re-computed independently with separate pandas code (no shared SQL).
29 matched on the first pass; the one mismatch (phone share of reports, 52.3% → 51.9%) came from a denominator that excluded small channels and was fixed in `queries.sql`.
