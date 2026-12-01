# RailPulse

**Railway network reliability and delay-propagation analysis built on GTFS Schedule data.**

> **Status: early development.** RailPulse is working towards `v0.1.0`. Right
> now it can load, validate and summarize a GTFS feed, and build and measure
> its stop-to-stop network. Everything else in this README is marked as
> planned until it has been built and tested.

## Why RailPulse?

When one train runs late, the delay can carry on to every later stop on its
trip and, in a real network, to other services. Many railway and transit
agencies publish their timetables in the open
[GTFS Schedule](https://gtfs.org/documentation/schedule/reference/) format, so
this structure can be studied with ordinary software.

RailPulse is an independent engineering and data-analysis project. It aims to:

1. read and check GTFS Schedule feeds,
2. turn scheduled services into a directed network of stops,
3. measure the structure of that network and the importance of each stop,
4. simulate a delay on one scheduled trip and follow it through the trip's
   later stops,
5. present the results as reproducible figures, tables and tests.

**What RailPulse does not do:** GTFS Schedule describes *planned* service, not
what trains actually did. RailPulse therefore does not predict real-world
delays. Its delay model will be a controlled simulation with explicitly stated
assumptions.

## Feature status

| Feature | Status |
|---|---|
| Load a GTFS feed from a `.zip` file or a folder (`stops`, `routes`, `trips`, `stop_times`) | Implemented |
| Clear errors for missing, empty, malformed or non-UTF-8 files | Implemented |
| `railpulse summary`: row counts, validation report, file inventory and caveats | Implemented |
| Synthetic sample feed for offline tests | Implemented |
| GTFS time parsing and formatting in service-day seconds, including times after `24:00:00` | Implemented |
| Validation of columns, identifiers, references, `stop_sequence` and times, with row numbers | Implemented |
| Directed stop-to-stop network with repeated connections combined; platforms merged into stations by default | Implemented |
| Degree, betweenness centrality and fastest scheduled routes (`railpulse network`) | Implemented |
| Figures: network overview and centrality ranking, with CSV/JSON twins | Implemented |
| Single-trip downstream delay simulation with CSV/JSON export | Planned (week 4) |
| Figure: scheduled vs simulated times | Planned (weeks 4–5) |
| Service-date filtering, transfers, vehicle blocks, Monte Carlo scenarios, dashboard | Planned (v0.2.0) |

## Pipeline

Solid arrows are implemented; dashed arrows are planned.

```mermaid
flowchart LR
    feed["GTFS feed<br/>.zip or folder"] --> load["Load raw tables<br/>data_loader.py"]
    load --> validate["Parse times and validate<br/>time_utils.py, data_validation.py"]
    validate --> summary["Feed summary<br/>summary.py, cli.py"]
    validate --> network["Build directed network<br/>network_builder.py"]
    network --> metrics["Metrics, reports and figures<br/>network_metrics.py, network_report.py,<br/>visualization.py"]
    network -.-> simulate["Delay simulation<br/>week 4"]
```

## Data and licensing

- The only feed in this repository is a **synthetic sample feed**
  ([`data/sample/synthetic_gtfs/`](data/sample/)) written for RailPulse and
  covered by the MIT license. The Caltrain figures in `docs/figures/` are
  derived from Caltrain's data and are not covered by the MIT license; see
  [Example: Caltrain](#example-caltrain).
- To analyze a real network, download a GTFS Schedule feed yourself and put it
  in [`data/raw/`](data/raw/), which Git ignores. Check the feed's license
  before you use or share it. See [`data/raw/README.md`](data/raw/README.md).
- **Real railway feed used for testing: Caltrain.** The official download page
  and terms were checked on 2026-11-16. The feed was run locally on
  2026-11-23, and validation found no problems.

  The raw feed and data files derived from it, such as the node and edge CSVs,
  are not committed. The project owner decided on 2026-11-30 to publish
  analysis results only: two figures and summary figures, each with a data
  credit (see [Example: Caltrain](#example-caltrain)). How to get the feed
  yourself:
  [`data/raw/README.md`](data/raw/README.md#candidate-railway-feed-caltrain).

## Installation

You need Python 3.11 or newer. From the repository root:

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

`pip install -r requirements.txt` does the same thing. Dependencies are listed
once, in [`pyproject.toml`](pyproject.toml).

If PowerShell refuses to run `Activate.ps1`, skip activation and call the
environment's Python directly, for example `.\.venv\Scripts\python.exe -m pytest -q`.

## Usage

### Summarize a feed

```bash
railpulse summary --feed data/sample/synthetic_gtfs
```

`python -m railpulse.cli summary --feed data/sample/synthetic_gtfs` is
equivalent. `--feed` accepts a `.zip` file or a folder. Output on Windows:

```text
RailPulse feed summary
Feed: data\sample\synthetic_gtfs (directory)

  File            Rows
  stops.txt          5
  routes.txt         3
  trips.txt          6
  stop_times.txt    19

Other .txt files (not loaded): agency.txt, calendar.txt, feed_info.txt

Validation: no problems found (checked required columns, identifiers,
  references, stop_sequence and times).

Notes
  - No service date is selected, so the counts include trips from every
    service calendar in the feed.
```

The validation report lists every problem at once, with the row numbers
where it occurs. Below is the output for a copy of the sample feed that was
broken on purpose. One stop time refers to a stop that doesn't exist. Another
leaves before it arrives. A new route has no trips.

```text
Validation: 2 errors, 1 warning
  - ERROR stop_times.txt: 1 row refers to a stop_id that is not in stops.txt
    (for example '9999'). Row 3.
  - ERROR stop_times.txt: 1 row has a departure_time earlier than its
    arrival_time. Row 7.
  - WARNING routes.txt: 1 route has no trips in trips.txt. Row 4.
```

After the report, the command prints
`railpulse: error: the feed failed validation with 2 errors; see the report above.`
to stderr. Errors make the feed unsafe to analyze. Warnings are worth reading
but don't make it unusable.

A feed that can't be read at all gets a one-line error and no Python
traceback. For example, here is a ZIP made from the folder rather than from the
folder's contents:

```text
railpulse: error: GTFS feed downloaded_feed.zip is missing required file(s): stops.txt, routes.txt, trips.txt, stop_times.txt. Found gtfs/routes.txt, gtfs/stop_times.txt, gtfs/stops.txt, gtfs/trips.txt in a subfolder; GTFS files must be at the top level of the feed, so re-create the ZIP from inside that folder.
```

Exit codes: `0` success, including feeds with validation warnings only; `1` a
feed that can't be read or that has validation errors; `2` invalid
command-line usage.

### Analyze the network

```bash
railpulse network --feed data/sample/synthetic_gtfs --path 0100 0400
```

This turns the timetable into a directed network. Every trip, taken in
`stop_sequence` order, links each stop to the next one it calls at. Trips
between the same two stops in the same direction share one connection, which
records:

- how many trips use it, and which routes they belong to;
- the median scheduled travel time, measured from departure to the next
  arrival.

The command validates the feed first and refuses one with validation errors.
Output on Windows:

```text
RailPulse network analysis
Feed: data\sample\synthetic_gtfs (platforms merged into stations)

  Nodes                                5
  Directed edges                       9
  Strongly connected groups            1
  Weakly connected groups              1
  Edges with interpolated times        2
  Edges with 0 s travel time           0

Top 5 stops by betweenness centrality
  Rank  Stop                        Betweenness   In  Out
     1  Cedar Park (0300)                 0.833    4    3
     2  Birch Lane (0200)                 0.250    2    2
     3  Alderbrook Junction (0100)        0.000    1    2
     4  Dunmore Hill (0400)               0.000    1    1
     5  Elmstead Halt (0500)              0.000    1    1

Fastest scheduled route: 31 min
  Alderbrook Junction (0100)
  -> Cedar Park (0300)  (+18 min)
  -> Dunmore Hill (0400)  (+13 min)

Files written
  outputs\reports\network_nodes.csv
  outputs\reports\network_edges.csv
  outputs\reports\network_summary.json
  outputs\figures\network_overview.png
  outputs\figures\centrality_ranking.png

Notes
  - Centrality describes the network's structure. It doesn't measure passenger
    numbers, real-world importance or the risk of delays.
  - Travel times are medians of scheduled times between consecutive stops. A
    route's time adds them up, leaves out waiting and transfers, and may
    combine segments that no single trip runs end to end, so it is an
    optimistic estimate.
  - No service date is selected, so trip counts include every service calendar
    in the feed.
  - 1 stop time has no scheduled time; travel times there were interpolated by
    stop count.
```

**Reading the output.** Betweenness centrality is the share of other stop
pairs whose fastest scheduled route passes through a stop. Cedar Park lies on
10 of the 12 such pairs. The fastest route from 0100 to 0400 takes the express,
which skips Birch Lane, so it calls at Cedar Park only.

**Options:**

- `--output DIR` changes where files go; the default is `outputs/`.
- `--stop-level` keeps platforms as separate nodes instead of merging them into
  their `parent_station`.
- `--top N` sets how many stops are listed.
- `--path FROM TO` prints the fastest route between two stops. A platform's ID
  finds its station.
- `--credit TEXT` prints a data attribution on both figures and stores it in
  the JSON summary.

The figures below were generated from the synthetic sample:

![Network overview of the synthetic sample feed](docs/figures/sample_network_overview.png)

![Betweenness centrality ranking of the synthetic sample feed](docs/figures/sample_centrality_ranking.png)

### Example: Caltrain

Caltrain's commuter rail line on the San Francisco Peninsula, from its public
GTFS feed downloaded on 2026-11-23. The feed itself isn't in this repository;
[`data/raw/README.md`](data/raw/README.md#candidate-railway-feed-caltrain)
explains how to get it. The figures were made with:

```bash
railpulse network --feed data/raw/caltrain-ca-us.zip --credit "Data: Caltrain GTFS feed (Peninsula Corridor Joint Powers Board), downloaded 2026-11-23. RailPulse is not affiliated with or endorsed by Caltrain."
```

**Network:** 30 stations and 78 directed connections, with every
station reachable from every other. With `--stop-level`, the same feed gives 60
platforms in two separate parts, one per direction. That is why platforms are
merged by default.

**Highest betweenness:** Palo Alto (0.517), Redwood City (0.512), Mountain View
(0.488), Hillsdale and Sunnyvale (0.468 each). On a single line, stations near
the middle lie on the fastest routes of the most station pairs, so they rank
highest. The values describe the timetable's structure, not passenger numbers.

![Network overview of Caltrain's scheduled service](docs/figures/caltrain_network_overview.png)

![Betweenness centrality ranking of Caltrain stations](docs/figures/caltrain_centrality_ranking.png)

*Data: Caltrain GTFS feed (Peninsula Corridor Joint Powers Board), downloaded
2026-11-23, used under Caltrain's developer terms. RailPulse is not affiliated
with or endorsed by Caltrain. Caltrain's name is used only to identify the data
source.*

### Delay simulation

Planned for week 4. It will be added to this section once it works.

## Assumptions and limitations

- The loader keeps every value as text, so identifiers such as `0100` and times
  such as `25:12:00` are never altered. Only empty fields count as missing.
- Times are seconds since the start of the service day, so `25:10:00` is
  90,600 seconds and not a clock time.
- Most validation rules come from the GTFS reference. Two are RailPulse's own:
  every stop time needs a `stop_id`, so GTFS-Flex isn't supported, and times
  must not go backwards along a trip.
- No service date is selected yet: every trip in the feed is included.
- The network shows scheduled service between stops, not physical track.
- By default, platforms are merged into their station.
- Stops without times get interpolated times, shared out by stop count.
- Centrality is a structural measure, not passenger numbers or risk.

Full lists: [`docs/assumptions.md`](docs/assumptions.md) and
[`docs/limitations.md`](docs/limitations.md).

## Tests and reproducibility

```bash
pytest -q
```

The tests use only the synthetic sample feed and copies of it that they change
on purpose, so they run offline. They cover:

- loading from folders and ZIP files, keeping values as raw text, and every
  missing-file and unreadable-file error;
- valid, invalid and boundary GTFS times;
- every validation rule, each broken one at a time;
- network construction, with travel times worked out by hand: stop order,
  no invented reverse edges, combining repeated edges, interpolation and
  platform merging;
- centrality and fastest routes, checked against hand calculations;
- the figures, reports, summary and command-line interface.

`pytest` also runs the examples in docstrings. The environments used for each
verified run are recorded in [`docs/development_log.md`](docs/development_log.md).

## Project structure

```text
railpulse/
├── data/
│   ├── raw/                    # your downloaded feeds (git-ignored)
│   ├── processed/              # derived data, later milestones (git-ignored)
│   └── sample/synthetic_gtfs/  # tiny synthetic feed for tests and examples
├── docs/                       # assumptions, limitations, development log
│   └── figures/                # README figures, generated from the sample feed
├── outputs/
│   ├── figures/                # generated figures (git-ignored)
│   └── reports/                # generated reports (git-ignored)
├── src/railpulse/
│   ├── data_loader.py          # read a GTFS .zip or folder as raw text tables
│   ├── time_utils.py           # GTFS times <-> service-day seconds
│   ├── data_validation.py      # columns, identifiers, references, sequences, times
│   ├── summary.py              # row counts, validation report and caveats
│   ├── network_builder.py      # directed stop-to-stop network
│   ├── network_metrics.py      # size, degree, betweenness, fastest routes
│   ├── network_report.py       # CSV/JSON reports and terminal text
│   ├── visualization.py        # network and ranking figures
│   ├── cli.py                  # `railpulse` command
│   └── errors.py               # exception hierarchy
├── tests/
├── pyproject.toml              # package metadata and dependencies
└── requirements.txt            # installs the package with dev extras
```

`delay_simulator.py` will be added in week 4.

## Roadmap

- [x] **Week 1:** project setup, synthetic feed, GTFS loading, `summary` command
- [x] **Week 2:** GTFS time parsing and input validation
- [x] **Week 3:** directed network, metrics, first figures
- [ ] **Week 4:** single-trip delay simulation and export
- [ ] **Week 5:** figures, methodology, assumptions and limitations
- [ ] **Week 6:** `v0.1.0` release and first blog post
- [ ] **v0.2.0 (ideas):** service-date filtering, transfers, vehicle blocks,
      delay recovery, Monte Carlo scenarios, interactive dashboard

## Acknowledgments and data attribution

- Feed format: the [GTFS Schedule reference](https://gtfs.org/documentation/schedule/reference/).
- Sample data: written for this project.
- Caltrain example: analysis results derived from the Caltrain GTFS feed
  (Peninsula Corridor Joint Powers Board), downloaded 2026-11-23. The feed
  itself isn't included. RailPulse is not affiliated with or endorsed by
  Caltrain.
- Built with [pandas](https://pandas.pydata.org/),
  [NetworkX](https://networkx.org/) and [Matplotlib](https://matplotlib.org/),
  and tested with [pytest](https://pytest.org/).

## License

[MIT](LICENSE), except the Caltrain figures in `docs/figures/caltrain_*.png`,
which are derived from Caltrain's data and subject to its terms. Feeds that you
download keep their own licenses.
