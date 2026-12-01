# Development log

One entry per work session: what changed, why, how it was verified, and what
comes next. The newest entry is at the top.

## 2026-11-30: Publishing Caltrain analysis results

### Decision

The project owner chose to publish Caltrain *analysis results*: the network
figure, the centrality ranking and summary figures in the README. The
alternatives were publishing nothing (the earlier decision, recommended) or
also committing the raw feed.

Before deciding, the owner was shown both sets of terms:

- the developer licence grants revocable rights to use, reproduce and
  redistribute the data;
- the general Terms of Use limit commercial and derivative use.

The raw feed and derived data files, such as the node and edge CSVs, stay out
of the repository.

### What changed

- `railpulse network --credit TEXT`, and a `credit` argument for
  `write_network_outputs`, `plot_network` and `plot_centrality_ranking`. The
  credit is printed as the figures' last subtitle line, so it stays with an
  image that is shared on its own. It is also stored in the JSON summary.
- `docs/figures/caltrain_network_overview.png` and
  `caltrain_centrality_ranking.png`, generated with the command shown in the
  README. Their credit names the publisher and the download date, and says
  that RailPulse isn't affiliated with Caltrain.
- README: an "Example: Caltrain" section, and data attribution in the
  acknowledgments. `data/raw/README.md` records the decision.
- Three tests: the credit is the last subtitle line in both figures, and it
  reaches the JSON summary through the CLI. The JSON summary now also has a
  `credit` field (`null` by default).

### Verification

- `pytest -q`: 238 passed (Python 3.12.10, pandas 3.1.0, networkx 3.7,
  matplotlib 3.11.2).
- Both Caltrain figures were inspected after rendering. The credit at first
  ran to the ranking figure's edge, so it is now wrapped at 64 characters,
  like the rest of the subtitle.

## 2026-11-28: Week 3, network construction and metrics

### Goal

Build a directed stop-to-stop network from consecutive stops, combine repeated
edges, and compute the network summary, centrality and weighted shortest
paths. Produce a network figure and a centrality ranking.

### What was built

| Area | Files |
|---|---|
| Network | `src/railpulse/network_builder.py`: `build_network` |
| Metrics | `src/railpulse/network_metrics.py`: `summarize_network`, `node_metrics`, `shortest_path` |
| Reports | `src/railpulse/network_report.py`: node and edge CSVs, a JSON summary, terminal text |
| Figures | `src/railpulse/visualization.py`: network overview and centrality ranking |
| CLI | `railpulse network --feed PATH [--output DIR] [--stop-level] [--path FROM TO] [--top N]` |
| Validation | `stops.parent_station` must refer to a stop in `stops.txt` |
| Errors | `NetworkError` for unknown stops and missing routes |
| Dependencies | networkx, matplotlib, and numpy (already used directly in week 2 but not declared) |
| Tests | `test_network_builder.py`, `test_network_metrics.py`, `test_network_report.py`, `test_visualization.py`, shared helpers in `tests/feed_edits.py`; CLI tests extended |
| Docs | README (usage, figures), `docs/assumptions.md` (new section), `docs/limitations.md`, `docs/figures/` |

### Decisions and reasons

- **Platforms are merged into stations by default, with `--stop-level`
  available** (decided by the project owner). Caltrain shows why. At platform
  level its network has 60 nodes in two separate parts, one per direction, and
  60 strongly connected groups, because no platform can be reached again from
  itself. At station level it has 30 nodes forming one strongly connected
  group.
- **Untimed stops are interpolated linearly by stop count** (decided by the
  project owner). Each edge records how many of its times were interpolated.
- **Travel time runs from departure to the next arrival, and the median is
  used.** Dwell time belongs to the stop, not the edge. The median keeps one
  unusual trip from shifting the weight.
- **Zero-second edges are allowed and counted.** The handoff asks for
  positive weights. Zero occurs legitimately in timetables that only give
  minutes, and Dijkstra's algorithm handles it. Negative, missing and
  non-finite weights are rejected.
- **Betweenness is weighted by travel time.** It counts the fastest routes,
  not the ones with the fewest stops. Above 2,000 nodes it is estimated from
  500 sampled sources with a fixed seed, and the report says so. That is the
  "documented option" for large networks the handoff asks for.
- **The route's time is labelled optimistic.** Running it on Caltrain showed
  that the fastest route can combine express segments that no single train
  runs end to end. The report and the docs say so.
- **The validation before building the network now covers
  `parent_station`.** Merging depends on it, and it is a GTFS reference
  between tables that week 2 didn't check.
- **README figures come from the synthetic sample only.** Figures derived
  from Caltrain stay in the git-ignored `outputs/`, in line with the data
  decision of 2026-11-16.
- **Figure style.** The figures were drawn after loading the dataviz
  guidance:
  - one highlight color, `#2a78d6`, checked with its palette validator, which
    passed every check against the light surface;
  - grays for context, solid hairline gridlines and ink-colored text;
  - stops with zero betweenness are left out of the ranking, and the subtitle
    says how many;
  - each figure has a CSV twin.

  Rendering the figures and looking at them led to three fixes: a subtitle
  that was cut off, empty rows for zero values, and a title that said
  "stations" when no platform had been merged.
- **matplotlib's lower bound is 3.10.7, not 3.9.** Testing the lowest allowed
  versions showed that matplotlib up to 3.10.6 emits a deprecation warning when
  imported with the current pyparsing (3.3.3). The tests treat warnings as
  errors. 3.10.7 is the first version without the warning.
- **numpy is now declared.** `data_validation.py` has imported it since week
  2, but it was only installed as a dependency of pandas.

### Results

| Feed | Nodes | Edges | Strong groups | Interpolated edges | Time |
|---|---|---|---|---|---|
| Synthetic sample | 5 | 9 | 1 | 2 | — |
| Caltrain (stations) | 30 | 78 | 1 | 0 | ~1.8 s including start-up |
| Caltrain (`--stop-level`) | 60 | 78 | 60 | 0 | — |

On the sample, every edge, travel time, degree, betweenness value and the
fastest route match hand calculations. These hand-calculated values are what
the tests check. No Caltrain output files are committed.

### Verification

`pytest -q`: 232 tests plus 3 docstring examples, 235 in all.

| Python | pandas | numpy | networkx | matplotlib | Result |
|---|---|---|---|---|---|
| 3.12.10 | 3.1.0 | 2.5.4 | 3.7 | 3.11.2 | 235 passed |
| 3.11.9 | 3.1.1 | 2.4.6 | 3.6.1 | 3.11.2 | 235 passed |
| 3.11.9 | 2.2.3 | 2.4.6 | 3.2.1 | 3.10.7 | 235 passed (lowest allowed versions) |

pytest 9.2.0 everywhere, on Windows 11. The 3.11 environments were new
temporary virtual environments outside the repository.

**Mutation check.** 15 new mutants were tested on week 3 code, with the same
method as before (only `tests/` is run). The first run caught 12. The three
that passed were all cases where the sample data happened to give the same
answer either way:

- the mean instead of the median: the sample's travel times are symmetric;
- counting passes instead of trips: no sample trip passes an edge twice;
- shortest paths ignoring weights: the sample's fastest route is also the
  one with the fewest edges.

Each now has a test that tells the two apart. After that, all 15 are caught,
as are the 12 mutants from week 2.

**Manual run.** The README's network output was produced by the README
command, and a script confirmed that it matches the actual output exactly.
Figures for the sample and for Caltrain were rendered and inspected.

### Known limitations

See `docs/limitations.md`. The main ones:

- fastest routes leave out waiting and transfers, and may combine trips;
- all service days are combined;
- interpolation ignores distance;
- the network has been tried on one real feed only.

### Next steps (week 4)

`delay_simulator.py`:

1. Take a `trip_id`, a starting stop and a delay in seconds or minutes.
2. Add the delay unchanged to every stop from the starting stop onwards, with
   no recovery. Stops before it keep their scheduled times.
3. Return a table with these columns:
   - `stop_sequence`, `stop_id`, `stop_name`;
   - scheduled and simulated arrival and departure, both in seconds and as
     `HH:MM:SS`;
   - the delay;
   - a `time_source` column (`scheduled` or `interpolated`).
4. Reject an unknown trip, or a stop the trip doesn't call at, with a clear
   error.
5. Add `railpulse simulate-delay` with CSV/JSON export to `outputs/reports/`.
   Label every result as simulated.

Two things to decide with the project owner first:

- If the trip calls at the starting stop more than once, which call should the
  delay start at?
- Should interpolated stop times appear in the output, and if so, how should
  they be marked?

## 2026-11-23: Week 2, first real feed (Caltrain)

### Goal

Run the loader and validation on a real railway feed, with the project owner's
approval to download it. Fix any rule that reports a problem that isn't real.

### What was done

- Checked the file before downloading. A `HEAD` request returned
  173,654 bytes, `application/zip`, last modified 2026-11-13.
- Downloaded the file to `data/raw/caltrain-ca-us.zip`. `git check-ignore`
  confirmed that Git ignores it.
- Recorded the source, date, SHA-256 and terms in `data/raw/NOTES.md`, which
  Git also ignores.
- Listed the archive's contents before reading it: 28 files, about 0.83 MB
  uncompressed, normal Deflate compression and no unsafe paths.
- Ran `railpulse summary`.
- Cross-checked the result with a separate script outside the repository.

### Results

`railpulse summary` reported no validation problems and exited with 0:

- 106 stops, 5 routes, 257 trips and 5,414 stop times;
- loading took about 0.01 s and validation about 0.03 s, not counting Python
  start-up.

The separate cross-check agreed with the validation:

- every trip has stop times;
- no time is blank, and every stop time has `timepoint=1`;
- 161 stop times are at or after `24:00:00` (the latest is `25:29:00`), and
  they parse correctly;
- `stop_times.txt` isn't sorted by trip and `stop_sequence` in the file. That
  confirms why the order has to come from `stop_sequence`.

**One false caveat, fixed.** The feed contains a `frequencies.txt` with a
header and no rows. The summary still said that frequency-based service isn't
modeled, which wasn't true for this feed. Now:

- `frequencies.txt` is loaded whenever it is present (`OPTIONAL_TABLES` in
  `data_loader.py`);
- its row count appears in the summary;
- the caveat appears only if the file has at least one row.

Four tests cover this: loading from a folder and from a ZIP, an empty file,
and a header-only file.

**Found for week 3: platforms and stations.** Every stop time refers to a
platform (`location_type` 0), and every platform has a `parent_station`.
`stops.txt` also lists stations and entrances. At each station, trains in
different directions stop at different platforms. A graph of stops would
therefore turn one station into separate nodes. Week 3 has to decide whether
to merge platforms into their stations.

### Verification

| Python | pandas | numpy | pytest | Result |
|---|---|---|---|---|
| 3.12.10 | 3.1.0 | 2.5.4 | 9.2.0 | 168 passed |
| 3.11.9 | 3.1.1 | 2.4.6 | 9.2.0 | 168 passed |
| 3.11.9 | 2.2.3 | 2.4.6 | 9.2.0 | 168 passed |

**Mutation check.** 12 mutants, the ten from 2026-11-16 plus two for this
fix, were all caught:

- the caveat shown for a header-only `frequencies.txt`;
- `frequencies.txt` not loaded.

**A problem with the check itself.** Since pytest started collecting doctests
from `src/` (`--doctest-modules`), it imports the real package during
collection. That happens before the mutant placed on `PYTHONPATH` is imported,
so a first run reported both new mutants as "not caught". The check now runs
`pytest tests`.

The results from 2026-11-16 are still valid, because they were produced
before that configuration change.

### Next steps

1. Week 3: `network_builder.py`. First decide two things with the project
   owner:
   - whether platforms are merged into their parent stations;
   - how stops without times are handled.
2. Then build directed edges between consecutive stops, combine repeated
   edges (trip count, route IDs, median scheduled travel time) and add
   networkx.
3. `network_metrics.py`: degree, centrality and weighted shortest paths, with
   a size warning before computing betweenness on large graphs.

## 2026-11-16: Week 2, time parsing and validation

### Goal

Parse GTFS times, validate the core tables, and show the results in
`railpulse summary`. Before using a real feed, check whether the candidate
railway feed may be downloaded and how its terms work. The network model was
left for week 3.

### What was built

| Area | Files |
|---|---|
| Times | `src/railpulse/time_utils.py`: `parse_gtfs_time`, `format_gtfs_time`, `parse_gtfs_times` (whole columns) |
| Validation | `src/railpulse/data_validation.py`: `validate_feed`, `ValidationReport`, `ValidationIssue` |
| Errors | `src/railpulse/errors.py`: `InvalidTimeError`, `FeedValidationError` |
| Summary and CLI | `summary.py` prints the validation report; `cli.py` exits with 1 on validation errors |
| Tests | `tests/test_time_utils.py`, `tests/test_data_validation.py`; `test_summary.py` and `test_cli.py` extended |
| Docs | README, `docs/assumptions.md` (new week 2 section), `docs/limitations.md`, `data/raw/README.md` (Caltrain) |
| Config | `pyproject.toml`: pytest also runs docstring examples (`--doctest-modules`) |

### Decisions and reasons

- **Problems are collected into a report, and errors give exit code 1**
  (decided by the project owner, out of three options). The alternatives were
  "report but always exit 0", which hides problems from scripts, and "stop at
  the first error", which makes fixing a feed slow. Warnings don't change the
  exit code.
- **The rules were checked against the GTFS reference** (revised 2026-04-27)
  before coding. This corrected last week's plan in one place: GTFS requires
  an `arrival_time` at the first and last stop of a trip, but not a
  `departure_time`.
- **"stop_sequence increases along the trip" is checked as "no repeats".**
  Stops are ordered by the value itself, so a repeat is the only way to break
  the rule. A trip with a repeat has no defined order. The order checks skip
  it instead of guessing an order and reporting errors that might not be real.
- **Two rules are RailPulse's own, and are labelled as such.** Times must not
  go backwards along a trip, because week 3 uses travel times as edge weights.
  The reference doesn't state this rule outright. Every stop time needs a
  `stop_id`, so GTFS-Flex isn't supported.
- **Strict time format.** Times with surrounding spaces are rejected, not
  trimmed, and the error says why. The reference asks feeds not to contain
  extra spaces. Hours are limited to two digits (up to `99:59:59`), so parsing
  and formatting round-trip exactly.
- **Whole-column parsing.** `parse_gtfs_times` uses one regular expression on
  the whole column, because real `stop_times.txt` files can have millions of
  rows. A test checks that it agrees with the single-value parser on every
  valid and invalid example.
- **Row numbers, not line numbers.** Issues count data rows from 1 after the
  header. Line numbers would be wrong for files with blank lines or quoted line
  breaks.
- **No parsed tables are kept for week 3 yet.** Validation returns only a
  report. The network builder will decide what typed data it needs. Designing
  that now, with no code that uses it, would probably have to be redone.
- **Conditionally required columns aren't checked yet.** Examples are
  `stop_name` and the route names. The network and delay models don't depend
  on them, and their conditions depend on enumerations RailPulse doesn't
  validate yet. This is recorded in `docs/limitations.md`.

### Real-feed check: Caltrain

The project owner chose to check the terms first and to approve any download
separately. Only the official web pages were read; nothing was downloaded.

- The official page <https://www.caltrain.com/developer-resources> links to
  the feed at
  `https://data.trilliumtransit.com/gtfs/caltrain-ca-us/caltrain-ca-us.zip`.
  That address is on a third-party host, and the page doesn't state the size.
- Accessing the file means agreeing to Caltrain's Terms of Use.
- The page's Developer License Agreement allows use, reproduction and
  redistribution, but the general Terms of Use limit commercial and
  derivative use.
- The terms don't clearly allow republishing, so the feed and anything derived
  from it stay out of the repository, as the handoff requires. The source and
  a manual download procedure are documented in `data/raw/README.md`.

### Verification

Command: `pytest -q` from the repository root. It now runs 162 tests plus 2
docstring examples.

| Python | pandas | numpy | pytest | Result |
|---|---|---|---|---|
| 3.12.10 | 3.1.0 | 2.5.4 | 9.2.0 | 164 passed |
| 3.11.9 | 3.1.1 | 2.4.6 | 9.2.0 | 164 passed |
| 3.11.9 | 2.2.3 | 2.4.6 | 9.2.0 | 164 passed |

All runs were on Windows 11. The 3.11 runs used a new temporary virtual
environment outside the repository.

**Mutation check.** Ten deliberately broken copies of the package were tested,
each with one change, placed first on `PYTHONPATH`. The source wasn't edited.
The first run caught eight. The two that passed showed gaps in the tests:

- Not skipping trips with repeated `stop_sequence` values went unnoticed
  because the test's data happened to stay in order. The test now uses a
  repeat that would put 08:37 before 08:10 if the trip weren't skipped.
- Reporting blank references as unknown went unnoticed because the test didn't
  check that the blank value was reported only once. It now does.

After those fixes, all ten are caught:

- accepting minutes or seconds above 59;
- accepting three-digit hours;
- ordering stops by file row instead of `stop_sequence`;
- not bridging stops without times;
- keeping trips with repeated sequences;
- comparing `stop_sequence` as text;
- checking only the first stop for an arrival time;
- counting blank references as unknown;
- allowing a departure before the arrival;
- exiting with 0 on validation errors.

**Manual run.** `railpulse summary` on the sample printed "Validation: no
problems found" and exited with 0. On a copy broken in three places, it printed
the report shown in the README and exited with 1.

### Known limitations

See `docs/limitations.md`. The main ones:

- RailPulse still hasn't been run on a real feed, so unexpected errors on real
  data are possible.
- Validation covers the four core tables only. It doesn't check enumerations
  or conditionally required columns.
- GTFS-Flex isn't supported.
- Memory use on very large feeds hasn't been measured.

### Next steps

1. With the project owner's approval, download the Caltrain feed into
   `data/raw/`, which Git ignores. Run `railpulse summary` on it and record the
   results here. Adjust any rule that turns out to report problems that aren't
   real.
2. Week 3: `network_builder.py`. Sort each trip by `stop_sequence`, add a
   directed edge between consecutive stops, and combine repeated edges with
   trip counts, route IDs and the median scheduled travel time. Decide how
   stops without times are handled, and whether platforms are merged into
   their parent stations. Add networkx at that point.
3. Week 3: `network_metrics.py` with degree, centrality and weighted shortest
   paths, plus a size warning before computing betweenness on large graphs.

## 2026-10-30: Week 1, setup and GTFS loading

### Goal

Set up the repository, write a synthetic GTFS feed, load feeds from a ZIP or a
folder, provide a `summary` command, and test loading and missing-file errors.
Later milestones were deliberately left alone.

### What was built

| Area | Files |
|---|---|
| Packaging and repository | `pyproject.toml`, `requirements.txt`, `.gitignore`, `.gitattributes`, `LICENSE` (MIT) |
| Loader | `src/railpulse/data_loader.py`, `src/railpulse/errors.py` |
| Summary and CLI | `src/railpulse/summary.py`, `src/railpulse/cli.py` |
| Sample data | `data/sample/synthetic_gtfs/` (7 files), `data/sample/README.md` |
| Data folders | `data/raw/README.md`, `data/processed/README.md`, `outputs/*/.gitkeep` |
| Tests | `tests/conftest.py`, `tests/test_data_loader.py`, `tests/test_summary.py`, `tests/test_cli.py` |
| Documentation | `README.md`, `docs/assumptions.md`, `docs/limitations.md`, this log |

### Decisions and reasons

- **Only week 1 modules exist** (decided by the project owner). Modules such
  as `time_utils.py` and `network_builder.py` will be created in the week that
  implements them, so there are no empty placeholder files. For the same
  reason, `config.py` and the notebooks don't exist yet.
- **The summary shows row counts, the file inventory and caveats** (decided by
  the project owner). Statistics that depend on specific columns, such as
  route types, wait until columns are validated in week 2.
- **Dependencies are declared once, in `pyproject.toml`.** `requirements.txt`
  only contains `-e .[dev]`, so the two can't disagree. A dependency is added
  in the milestone that first uses it: pandas now, networkx and matplotlib in
  week 3. Version ranges are bounded on both sides (`pandas>=2.2,<4`,
  `pytest>=8,<10`), and both ends of the pandas range were tested (see below).
- **src layout with an installable package**, so tests run against the
  installed package rather than whatever happens to be on `sys.path`. The
  version is defined once, in `railpulse/__init__.py`.
- **The loader returns raw text.** It reads with `dtype=str`,
  `keep_default_na=False`, `na_values=[""]` and `encoding="utf-8-sig"`. As a
  result, identifiers keep leading zeros, times such as `25:12:00` are
  untouched, only empty fields are missing, and a byte-order mark is ignored.
  Converting types is left to the parsing and validation milestone, where it
  can be tested on its own.
- **The four core tables are required; nothing else is.** The GTFS
  specification also requires `agency.txt`, but RailPulse doesn't use it, so
  it isn't demanded. This is documented in `docs/assumptions.md`.
- **`shapes.txt` and the other optional files aren't loaded.** The summary
  lists them, which is enough for week 1, and loading only what is needed
  keeps memory use down on large feeds.
- **Errors explain what to do.** Every missing required file is reported at
  once. A required file found one folder too deep (a ZIP made from the folder
  rather than its contents) gets a hint. Empty files, malformed CSV, non-UTF-8
  text, corrupted ZIPs and ZIP compression methods Python can't read
  (Deflate64) all produce a `FeedLoadError` naming the file.
- **One base exception, `RailPulseError`.** The CLI catches it and prints a
  single `railpulse: error: ...` line with exit code 1. Anything else is a bug
  and keeps its traceback.
- **`summary.py` is a separate module.** The handoff's module list doesn't
  include one, but summarizing a feed is reporting rather than loading, and it
  will grow once validation and time parsing exist.
- **The synthetic feed contains awkward but legal GTFS cases on purpose**:
  leading-zero IDs, times after midnight, a one-digit hour, blank intermediate
  times, rows out of order, gaps in `stop_sequence`, an en dash, a quoted
  comma, a one-way service, and a stop pair shared by two routes. Each is
  explained in `data/sample/README.md`. The last two exist for week 3, so the
  sample won't need to change then.
- **Generated outputs are git-ignored.** Selected figures for the README can be
  copied into `docs/` when they exist.

### Verification

Command: `pytest -q` from the repository root.

| Python | pandas | numpy | pytest | Result |
|---|---|---|---|---|
| 3.12.10 | 3.1.0 | 2.5.4 | 9.2.0 | 49 passed |
| 3.11.9 | 3.1.0 | 2.4.6 | 9.2.0 | 49 passed |
| 3.11.9 | 2.2.3 | 2.4.6 | 9.2.0 | 49 passed |

All on Windows 11, offline apart from installing packages. The 3.11 runs used
a temporary virtual environment outside the repository.

**Mutation check.** To make sure the tests can actually fail, the loader was
broken on purpose in a throwaway pytest plugin, without editing the source:

- Using pandas' default missing-value strings: `test_na_like_strings_stay_text`
  failed.
- Letting pandas guess column types: 10 tests failed, including the
  leading-zero, raw-time and number-formatting tests.
- Sorting `stop_times` while loading:
  `test_row_order_of_the_file_is_preserved` failed.
- Removing the wrapper for unsupported ZIP compression:
  `test_unsupported_zip_compression_is_reported` failed with a raw
  `NotImplementedError`.

**Manual run.** `railpulse summary --feed data/sample/synthetic_gtfs` printed
the output shown in the README, with exit code 0. A ZIP whose files sit in a
`gtfs/` subfolder produced the one-line error shown in the README, with exit
code 1.

### Known limitations

See `docs/limitations.md`. The main ones: columns and references aren't
validated, times aren't parsed, no service date is selected,
`frequencies.txt` isn't expanded, and memory use on very large feeds hasn't
been measured. The loader hasn't been tried on a real third-party feed yet.

### Next steps (week 2)

1. `time_utils.py`: `parse_gtfs_time` and `format_gtfs_time` in
   service-day seconds, accepting `H:MM:SS` and hours of 24 or more. Reject
   malformed values, negative values and minutes or seconds of 60 or more with
   clear errors. Add unit tests for valid, invalid and boundary values.
2. `data_validation.py`: check required columns per table; look for empty or
   duplicate identifiers; check that `trips` → `routes`, `stop_times` →
   `trips` and `stop_times` → `stops` references exist; check that
   `stop_sequence` values are non-negative integers that are unique and
   increasing within each trip; check the first and last stop of each trip
   have times. Return a structured report and raise well-defined exceptions.
3. Show validation results in `railpulse summary`, and replace the "raw row
   counts" note once validation exists.
4. Before using a real feed: confirm that the Caltrain GTFS feed (or another
   railway feed) can currently be downloaded and check its license, then run
   the loader on it locally without committing the data.
