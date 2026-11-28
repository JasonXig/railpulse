# RailPulse

**Railway network reliability and delay-propagation analysis built on GTFS Schedule data.**

> **Status: early development.** RailPulse is working towards `v0.1.0`. Right
> now it can load, validate and summarize a GTFS feed; everything else in this
> README is marked as planned until it has been built and tested.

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
| Directed stop-to-stop network with repeated connections combined | Planned (week 3) |
| Degree, centrality and weighted shortest paths | Planned (week 3) |
| Single-trip downstream delay simulation with CSV/JSON export | Planned (week 4) |
| Figures: network overview, centrality ranking, scheduled vs simulated times | Planned (weeks 3–5) |
| Service-date filtering, transfers, vehicle blocks, Monte Carlo scenarios, dashboard | Planned (v0.2.0) |

## Pipeline

Solid arrows are implemented; dashed arrows are planned.

```mermaid
flowchart LR
    feed["GTFS feed<br/>.zip or folder"] --> load["Load raw tables<br/>data_loader.py"]
    load --> validate["Parse times and validate<br/>time_utils.py, data_validation.py"]
    validate --> summary["Feed summary<br/>summary.py, cli.py"]
    validate -.-> network["Build directed network<br/>week 3"]
    network -.-> metrics["Metrics and figures<br/>week 3"]
    network -.-> simulate["Delay simulation<br/>week 4"]
```

## Data and licensing

- This repository contains only a **synthetic sample feed**
  ([`data/sample/synthetic_gtfs/`](data/sample/)) written for RailPulse. It
  contains no third-party data and is covered by the MIT license.
- To analyze a real network, download a GTFS Schedule feed yourself and put it
  in [`data/raw/`](data/raw/), which Git ignores. Check the feed's license
  before you use or share it. See [`data/raw/README.md`](data/raw/README.md).
- **Real railway feed used for testing: Caltrain.** The official download page
  and terms were checked on 2026-11-16. The feed was run locally on
  2026-11-23, and validation found no problems.

  The terms don't clearly allow republishing the data. Neither the feed nor
  data files derived from it are committed here. How to get it yourself:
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

### Network analysis and delay simulation

Planned for weeks 3 and 4. They will be added to this section once they work.

## Assumptions and limitations

- The loader keeps every value as text, so identifiers such as `0100` and times
  such as `25:12:00` are never altered. Only empty fields count as missing.
- Times are seconds since the start of the service day, so `25:10:00` is
  90,600 seconds and not a clock time.
- Most validation rules come from the GTFS reference. Two are RailPulse's own:
  every stop time needs a `stop_id`, so GTFS-Flex isn't supported, and times
  must not go backwards along a trip.
- No service date is selected yet: every trip in the feed is included.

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
- the summary and the command-line interface.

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
├── outputs/
│   ├── figures/                # generated figures (git-ignored)
│   └── reports/                # generated reports (git-ignored)
├── src/railpulse/
│   ├── data_loader.py          # read a GTFS .zip or folder as raw text tables
│   ├── time_utils.py           # GTFS times <-> service-day seconds
│   ├── data_validation.py      # columns, identifiers, references, sequences, times
│   ├── summary.py              # row counts, validation report and caveats
│   ├── cli.py                  # `railpulse` command
│   └── errors.py               # exception hierarchy
├── tests/
├── pyproject.toml              # package metadata and dependencies
└── requirements.txt            # installs the package with dev extras
```

Modules for later milestones (`network_builder.py`, `network_metrics.py`,
`delay_simulator.py`, `visualization.py`) will be added when they are built.

## Roadmap

- [x] **Week 1:** project setup, synthetic feed, GTFS loading, `summary` command
- [x] **Week 2:** GTFS time parsing and input validation
- [ ] **Week 3:** directed network, metrics, first figures
- [ ] **Week 4:** single-trip delay simulation and export
- [ ] **Week 5:** figures, methodology, assumptions and limitations
- [ ] **Week 6:** `v0.1.0` release and first blog post
- [ ] **v0.2.0 (ideas):** service-date filtering, transfers, vehicle blocks,
      delay recovery, Monte Carlo scenarios, interactive dashboard

## Acknowledgments and data attribution

- Feed format: the [GTFS Schedule reference](https://gtfs.org/documentation/schedule/reference/).
- Sample data: written for this project; no third-party data is included.
- Built with [pandas](https://pandas.pydata.org/) and tested with
  [pytest](https://pytest.org/).

## License

[MIT](LICENSE). Feeds that you download keep their own licenses.
