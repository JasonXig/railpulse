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

## Implemented: network model and metrics (week 3)

### Building the network

1. **The network shows scheduled service, not track.** Each trip, ordered by
   `stop_sequence`, adds a directed edge from every stop to the next stop it
   calls at. An express that skips stations therefore adds an edge between the
   stations where it does stop. No edge is added in the opposite direction
   unless a trip runs that way.

2. **Only the feed's own data is used.** The network is built only from a feed
   that passes validation. Only stops that some trip serves become nodes.
   Trips with a single stop time add no edges.

3. **Platforms are merged into stations by default** (decided by the project
   owner).

   - A stop with a `parent_station` becomes that station. Stops without a
     parent remain their own node.
   - `--stop-level` (or `merge_platforms=False`) keeps every `stop_id` as a
     separate node instead.
   - `stops.parent_station` must refer to a stop in `stops.txt`; validation
     checks this.

   *Why:* in many railway feeds, trains in each direction use their own
   platform, so a station would otherwise become two unconnected nodes.
   Caltrain is an example. Built from platforms, its network splits into two
   separate parts, one per direction, and each platform's centrality counts
   only half of the station's traffic.

4. **Consecutive stops at the same node add no edge.** A trip might move
   between two platforms of one station. With merging, both are the same node,
   and a self-loop would mean nothing. The graph counts these cases in
   `same_node_pairs_skipped`.

5. **Repeated edges are combined.** All trips between the same two nodes in
   the same direction share one edge. The edge records:

   - the trips (`trip_ids`, `trip_count`) and routes (`route_ids`);
   - the median, minimum and maximum travel time.

   `trip_count` counts distinct trips. A trip that passes the same edge twice
   counts once, but both passes contribute travel times.

6. **Travel time runs from departure to the next arrival.** Time spent
   standing at a stop isn't counted. The edge weight is the **median** over
   all trips. The median was chosen so that one unusually slow or fast trip
   doesn't shift the weight. With an even number of trips it is the mean of
   the middle two, so it can be a half second.

7. **Stops without times are interpolated by stop count** (decided by the
   project owner, following the GTFS reference's advice to estimate or
   interpolate such times).

   - A stop with only one of its two times arrives and leaves at that time.
   - A stop with neither gets a time on a straight line between the departure
     from the previous timed stop and the arrival at the next. The time is
     shared out evenly by the number of stops between them.

   Distances (`shape_dist_traveled`) aren't used, so the estimate is crude
   where stops are unevenly spaced. Each edge counts how many of its times
   involve an interpolated stop (`interpolated_trip_count`).

8. **Trip counts cover the whole feed.** No service date is selected, so
   weekday and weekend trips are counted together. `trip_count` is "trips in
   the feed", not "trips per day".

### Measuring the network

9. **Edge weights must be non-negative; zero is allowed.** Validation already
   rules out negative times. Zero travel time can occur between nearby stops
   in timetables that only give minutes. Shortest-path algorithms handle it,
   so it is counted and reported rather than rejected. A missing, negative or
   non-finite weight raises an error.

10. **Betweenness centrality is weighted by travel time.** It counts the
    fastest scheduled routes, not the routes with the fewest stops. It is
    normalized to the share of ordered pairs of other stops,
    (n − 1)(n − 2).

    Above 2,000 nodes it is estimated from 500 sampled source stops with a
    fixed random seed. The report says when this happens.

11. **Degree centrality follows NetworkX's definition for directed networks**:
    (in-degree + out-degree) / (n − 1). It can therefore exceed 1. For
    example, it is 1.75 for Cedar Park in the sample.

12. **Fastest routes add up median edge times.** They leave out waiting and
    transfer time. They may also combine segments that no single trip runs
    end to end, so a route's time is an optimistic estimate, not a journey
    time.

13. **Centrality describes structure only.** A high value means a stop lies
    on many fastest scheduled routes. It doesn't measure passenger numbers,
    real-world importance or the risk of delays.

14. **Figures place stops at their coordinates**, as longitude and latitude,
    without a map projection. The aspect ratio is adjusted for latitude. When
    any stop lacks coordinates, a force-directed layout with a fixed seed is
    used instead.

## Planned: delay simulation (week 4)

This describes the intended design. It will be expanded, with reasons and
tests, when the feature is built.

- The v0.1.0 delay model will add a constant delay to the selected trip from
  the chosen stop onwards, with no recovery.
