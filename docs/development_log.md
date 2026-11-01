# Development log

One entry per work session: what changed, why, how it was verified, and what
comes next. The newest entry is at the top.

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
