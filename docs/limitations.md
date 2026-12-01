# Limitations

This file lists what RailPulse can't tell you. Some limits come from the data,
some from the current stage of development. Read it before drawing conclusions
from any output.

## Limits of the data

- **Schedules aren't operations.** GTFS Schedule describes planned service. It
  contains no actual arrival or departure times and no record of past delays,
  so nothing in RailPulse is a measurement of real-world punctuality.
- **Results depend on the feed.** Data quality, coverage and how a feed
  represents things (for example stations versus platforms) vary between
  agencies. Each feed's license limits how it may be used and shared.
- **Missed connections need connection data.** A passenger transfer can only
  be analyzed when the feed provides usable transfer rules. Being close to
  another stop doesn't by itself mean a transfer is possible.

## Current stage (after week 3)

### Network and metrics

- **No waiting or transfers.** The network knows how long trips take between
  stops, but not how long a passenger waits for the next train. Fastest
  routes are therefore optimistic.
- **One network for the whole feed.** Without a service date, weekday,
  weekend and holiday trips are combined.
- **Interpolation ignores distance.** Stops without times share the time
  between timed stops evenly. The real running times may differ.
- **`--stop-level` can split stations.** If each direction uses its own
  platform, the network at platform level splits into one part per direction.
- **Large networks get estimated betweenness.** Above 2,000 nodes, it comes
  from 500 sampled source stops. It is reproducible but approximate.
- **Figures aren't maps.** Coordinates are plotted as-is, without a map
  projection or background.
- **Tested on one real feed.** The network was built for Caltrain only: 30
  stations, 78 edges, about 2 seconds including start-up. Feeds with GTFS-Flex
  or very large networks haven't been tried.

### Input and validation

- **Validation covers the core tables only.** It checks:
  - the columns of `stops`, `routes`, `trips` and `stop_times`;
  - identifiers and references between those tables;
  - `stop_sequence` values and times.

  It does **not** check:
  - columns that are required only under certain conditions, such as
    `stop_name`, `agency_id` and the route names;
  - the values of enumerations such as `route_type` and `location_type`;
  - whether a stop time refers to a station rather than a platform;
  - `service_id` against `calendar.txt` or `calendar_dates.txt`;
  - any optional file.

  A feed with no RailPulse errors isn't necessarily a fully valid GTFS feed.
  Dedicated GTFS validators check far more.
- **Two RailPulse rules are stricter than GTFS:** every stop time needs a
  `stop_id`, so GTFS-Flex services can't be analyzed, and times must not go
  backwards along a trip.
- **Tried on one real feed only.** The automated tests use the synthetic
  sample. Caltrain's feed was run by hand on 2026-11-23 (see the development
  log). Feeds from other publishers may still trigger unexpected errors.
- **Times above `99:59:59` are rejected.** GTFS writes hours with at most two
  digits, so a valid feed can't contain them.
- **No service-date selection.** Every trip in the feed is included, whichever
  days it runs on.
- **`frequencies.txt` isn't modeled.** Trips defined by headways are counted
  once, without their repeated departures.
- **Only the four core tables and `frequencies.txt` are loaded.** Other files,
  such as `calendar.txt`, `transfers.txt` and `shapes.txt`, are listed but not
  read.
- **Whole tables are held in memory as text.** That's fine for the sample and
  for small regional feeds, but memory use grows with feed size and hasn't been
  measured for very large feeds yet. Validation works on whole columns at once
  and makes temporary copies of `stop_times`, so it adds to that.
- **ZIP files are read with Python's `zipfile` module.** An archive that uses
  a compression method `zipfile` can't decompress, such as Deflate64, is
  rejected with an error asking you to extract it and pass the folder.

## Not modeled in v0.1.0 (by design)

Dispatch decisions, signalling blocks, track capacity and conflicts, vehicle
circulation, crew constraints, passenger demand and real-time control are all
outside the scope of v0.1.0. The planned delay model follows one trip at a
time and doesn't spread delays to other trips.
