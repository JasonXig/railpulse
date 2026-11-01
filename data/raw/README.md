# `data/raw/`: downloaded GTFS feeds

Put the GTFS Schedule feeds you download here, for example `data/raw/feed.zip`.
Git ignores everything in this folder except this README, so third-party data
can't be committed by accident.

## What RailPulse expects

- A **GTFS Schedule** (static timetable) feed, not GTFS Realtime.
- Either the original `.zip` file or the folder you extracted it into.
- The `.txt` files must be at the top level of the ZIP or folder, not inside a
  subfolder.
- `stops.txt`, `routes.txt`, `trips.txt` and `stop_times.txt` must be present.
  The summary lists any other GTFS files but doesn't load them yet.

Specification: <https://gtfs.org/documentation/schedule/reference/>

## Before you use a feed

1. Download it from the transport agency's official page or from a mirror that
   page links to. Don't scrape websites or get around access controls.
2. Read the feed's license or terms of use and write them down next to the file,
   for example in `data/raw/NOTES.md` (Git ignores that file too).
3. Don't commit the raw feed unless its license clearly allows redistribution.
   Even then, check how much it would add to the repository first.

A recommended railway feed will be documented here once its download page and
license terms have been checked. Until then, use the synthetic sample in
`data/sample/synthetic_gtfs/` or a feed you have checked yourself.

## Try it

```bash
railpulse summary --feed data/raw/feed.zip
```
