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

## Current stage (after week 1)

- **No validation yet.** The loader checks that the four required files exist
  and can be read as UTF-8 CSV. It doesn't yet check required columns,
  duplicate or empty identifiers, references between tables, or
  `stop_sequence` values. The summary therefore reports raw row counts.
- **Times aren't parsed yet.** They are kept as text until week 2.
- **No service-date selection.** Every trip in the feed is included, whichever
  days it runs on.
- **`frequencies.txt` isn't modeled.** Trips defined by headways are counted
  once, without their repeated departures.
- **Only the four core tables are loaded.** Other files, such as
  `calendar.txt`, `transfers.txt` and `shapes.txt`, are listed but not read.
- **Whole tables are held in memory as text.** That's fine for the sample and
  for small regional feeds, but memory use grows with feed size and hasn't been
  measured for very large feeds yet.
- **ZIP files are read with Python's `zipfile` module.** An archive that uses
  a compression method `zipfile` can't decompress, such as Deflate64, is
  rejected with an error asking you to extract it and pass the folder.

## Not modeled in v0.1.0 (by design)

Dispatch decisions, signalling blocks, track capacity and conflicts, vehicle
circulation, crew constraints, passenger demand and real-time control are all
outside the scope of v0.1.0. The planned delay model follows one trip at a
time and doesn't spread delays to other trips.
