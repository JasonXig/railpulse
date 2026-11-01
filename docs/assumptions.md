# Assumptions

This file records what RailPulse assumes about its input and its models, and
why. Assumptions that are already implemented are listed separately from those
planned for later milestones. Each milestone adds its own section when it is
built.

Specification used throughout: the
[GTFS Schedule reference](https://gtfs.org/documentation/schedule/reference/).

## Implemented: loading a feed (week 1)

1. **Input is a GTFS Schedule feed.** It can be a `.zip` archive or a folder,
   with the `.txt` files at the top level. GTFS Realtime isn't supported.

2. **Four tables are required:** `stops.txt`, `routes.txt`, `trips.txt` and
   `stop_times.txt`. If any are missing, the loader names all of them in a
   single error. Other GTFS files are optional, are listed by the summary, and
   aren't loaded yet.

   The GTFS specification itself also requires `agency.txt`, and requires
   `calendar.txt` and/or `calendar_dates.txt` depending on the feed. RailPulse's
   v0.1.0 analysis doesn't use them, so it doesn't insist on them. A feed that
   RailPulse loads is therefore not necessarily a fully valid GTFS feed.

3. **Every value is read as text.** Identifiers such as `trip_id`, `route_id`
   and `stop_id` stay strings with their leading zeros (`0100` stays `0100`).
   Numbers and times aren't converted when the feed is loaded. Typed parsing
   happens later, in steps that are tested separately.
   *Why:* GTFS defines identifiers as text, and automatic type detection
   silently corrupts them, for example by turning `0100` into `100`.

4. **Only an empty field is a missing value.** By default pandas also treats
   strings such as `NA`, `N/A`, `null` and `None` as missing. RailPulse turns
   that off because they can be legitimate values, such as a stop code `NA`.

5. **Files are UTF-8,** as GTFS requires. A UTF-8 byte-order mark at the start
   of a file is ignored. A file in any other encoding is rejected with an
   error instead of being guessed at.

6. **Rows keep their order in the file.** The loader doesn't sort anything.
   The order of stops within a trip comes from `stop_sequence`, and the network
   builder will sort by it (week 3).

7. **GTFS times are kept exactly as written,** for example `25:12:00` or
   `8:00:00`. They count time from the start of the service day and can go past
   `24:00:00`. In week 2 they will be parsed into seconds since the start of
   the service day, not into clock times.

8. **No service date is selected.** Counts, and later the analyses, cover every
   trip in the feed, whichever days it runs on. Filtering by calendar is
   planned for v0.2.0.

9. **Frequency-based service isn't expanded.** If `frequencies.txt` is
   present, the summary says so, and each trip it describes is counted once,
   as listed in `trips.txt`.

10. **Column names are used as written.** The loader doesn't trim spaces
    around header names; column validation (week 2) will report columns whose
    names are wrong.

11. **Only top-level `.txt` files belong to the feed.** Other files, such as a
    `README.md`, are ignored. If a required file is found one folder too deep,
    the error message says where it is.

## Planned: network model and delay simulation (weeks 3–4)

These describe the intended design. They will be expanded, with reasons and
tests, when the features are built.

- The graph will represent scheduled stop-to-stop service, not physical track.
- When several trips run between the same two stops in the same direction,
  they will share one directed edge whose attributes combine those trips.
- Centrality will describe the structure of the network, not passenger
  numbers, real-world importance or risk of failure.
- The v0.1.0 delay model will add a constant delay to the selected trip from
  the chosen stop onwards, with no recovery.
