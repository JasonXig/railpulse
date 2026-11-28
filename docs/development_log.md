# Development log

One entry per work session: what changed, why, how it was verified, and what
comes next. The newest entry is at the top.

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
