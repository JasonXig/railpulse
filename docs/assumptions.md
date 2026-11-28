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
   single error. Other GTFS files are optional and are listed by the summary.
   Apart from `frequencies.txt` (see item 9), they aren't loaded yet.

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
   `24:00:00`. The loaded tables keep the original text. Parsing into seconds
   is a separate step, described in the week 2 section below.

8. **No service date is selected.** Counts, and later the analyses, cover every
   trip in the feed, whichever days it runs on. Filtering by calendar is
   planned for v0.2.0.

9. **Frequency-based service isn't expanded.** `frequencies.txt` is loaded
   whenever it is present, so its rows can be counted. If it has rows, the
   summary says that frequency-based service isn't modeled, and each trip it
   describes is counted once, as listed in `trips.txt`. Some publishers
   include the file with a header and no rows, so a header-only file triggers
   no caveat. Caltrain's feed is an example.

10. **Column names are used as written.** The loader doesn't trim spaces
    around header names. A required column with a misspelled or padded name is
    therefore reported as missing by validation.

11. **Only top-level `.txt` files belong to the feed.** Other files, such as a
    `README.md`, are ignored. If a required file is found one folder too deep,
    the error message says where it is.

## Implemented: times and validation (week 2)

### Times

1. **A GTFS time becomes whole seconds since the start of the service day.**
   `08:05:00` is 29,100 and `25:10:00` is 90,600. The service day starts at
   "noon minus 12h", which is midnight except on days when daylight saving time
   changes. RailPulse doesn't convert times to dates or clock times. A
   `datetime` can't hold `25:10:00`, and the feed doesn't say which calendar
   date a trip runs on until a service date is chosen (planned for v0.2.0).

2. **Accepted format: `HH:MM:SS` or `H:MM:SS`.** Hours have one or two digits,
   so the latest time is `99:59:59`. Minutes and seconds have exactly two
   digits and range from `00` to `59`.

   Anything else is rejected with a message that says what is wrong. That
   includes negative times, missing parts, non-ASCII digits and surrounding
   spaces.

   *Why not trim spaces?* The GTFS reference says extra spaces should be
   removed from feeds because many parsers treat them as part of the value.
   Silently trimming them would hide a fault in the feed, so it is reported
   instead.

3. **Formatting always writes two-digit hours.** `format_gtfs_time` turns
   seconds back into `HH:MM:SS`. Every valid time survives a round trip,
   although `8:00:00` comes back as `08:00:00`.

### Validation

4. **Problems are collected, not raised one at a time.** `validate_feed` runs
   every check and returns a report, so all of a feed's problems can be fixed in
   one pass. The `summary` command prints the report and exits with code 1 if
   it contains an error (decided by the project owner).

   - **Errors** make later analysis unsafe.
   - **Warnings**, such as a trip with no stop times, don't change any results
     and don't affect the exit code.

5. **Required columns.** The columns the GTFS reference always requires are
   checked:

   - `stops.stop_id`
   - `routes.route_id` and `route_type`
   - `trips.route_id`, `service_id` and `trip_id`
   - `stop_times.trip_id` and `stop_sequence`

   RailPulse also requires `stop_times.stop_id`, `arrival_time` and
   `departure_time`. The reference requires these only in some cases, but the
   network and delay models need them.

   Columns that the reference requires only under conditions, such as
   `stop_name`, `agency_id` and the route names, aren't checked yet.

6. **Identifiers.** A required value that is empty is an error. `stop_id`,
   `route_id` and `trip_id` must be unique in their own tables. Identifiers are
   compared as text, so `100` and `0100` are different stops.

7. **References.** These references must point to an existing row:
   `trips.route_id` → `routes`, `stop_times.trip_id` → `trips` and
   `stop_times.stop_id` → `stops`. A blank reference is reported as a missing
   value, not also as an unknown one.

8. **`stop_sequence`.** Each value must be a non-negative integer and must not
   repeat within a trip. Values are compared as numbers, so `1` and `01`
   repeat. Gaps such as 10, 30, 40 are fine.

   The reference also says the values "must increase along the trip". RailPulse
   orders stops by this value, so that rule can only be broken by a repeat.
   File order doesn't matter.

   A trip with a repeated value has no defined stop order. The checks that
   depend on order skip that trip rather than guess an order.

9. **Required times, as the GTFS reference states them.**

   - The first and last stop of a trip (by `stop_sequence`) need an
     `arrival_time`. The reference doesn't require a `departure_time` there,
     so neither does RailPulse.
   - A stop with `timepoint=1` needs both times.
   - Intermediate stops without `timepoint=1` may have blank times.

10. **Times must not go backwards along a trip (a RailPulse rule).** A
    stop's `departure_time` must not be earlier than its `arrival_time`. Each
    stop's first known time must not be earlier than the last known time at an
    earlier stop of the same trip. Stops without times are skipped over, so
    the check still works across them. Equal times are allowed.

    *Why:* the reference says no ordering rule in so many words, although it
    describes trip times as always increasing. RailPulse makes it an error
    because the week 3 network uses travel times between stops as edge
    weights, and a negative weight would make shortest paths meaningless.

11. **GTFS-Flex isn't supported (a RailPulse rule).** The reference lets a
    stop time name a `location_id` or `location_group_id` instead of a
    `stop_id`, for on-demand services. RailPulse needs a `stop_id` on every
    stop time, so such rows are errors. The message mentions Flex when those
    columns are present. Railway feeds rarely use Flex.

12. **Row numbers** in the report count data rows from 1, starting after the
    header row. This stays correct even if the file has quoted line breaks or
    blank lines, which would shift editor line numbers.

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
