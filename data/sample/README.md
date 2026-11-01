# Synthetic GTFS sample feed

`synthetic_gtfs/` is a tiny GTFS Schedule feed written by hand for RailPulse's
tests and examples. Every name, identifier, coordinate and time in it is
made up. It contains no third-party data and is covered by this repository's
MIT license.

## The fictional network

*RailPulse Demo Railway* has a four-stop main line and a one-stop branch. All
routes use `route_type` 2 (rail).

```mermaid
graph LR
    A["0100 Alderbrook Junction"] --- B["0200 Birch Lane"] --- C["0300 Cedar Park"] --- D["0400 Dunmore Hill"]
    C --- E["0500 Elmstead Halt"]
```

| `trip_id` | Route | `service_id` | Stops in `stop_sequence` order | Scheduled span |
|---|---|---|---|---|
| 101 | 01 Local | WKDY | 0100 → 0200 → 0300 → 0400 | 8:00:00 – 08:37:00 |
| 102 | 01 Local | WKDY | 0100 → 0200 → 0300 → 0400 | 09:00:00 – 09:39:00 |
| 151 | 01 Local | WKDY | 0400 → 0300 → 0200 → 0100 | 17:00:00 – 17:36:00 |
| 201 | 02 Express | WKND | 0100 → 0300 → 0400 | 24:40:00 – 25:12:00 |
| 301 | 03 Branch | WKDY | 0300 → 0500 | 08:30:00 – 08:41:00 |
| 302 | 03 Branch | WKDY | 0500 → 0300 | 09:00:00 – 09:11:00 |

The coordinates in `stops.txt` are arbitrary and don't describe a real place.
`example.com` URLs are reserved for examples (RFC 2606).

## Deliberate quirks

Real feeds aren't tidy, so the sample includes some legal but awkward cases.
Each one is there so that a test can check RailPulse handles it on purpose:

| Quirk | Where | What it checks |
|---|---|---|
| Identifiers with leading zeros | `stop_id` 0100–0500, `route_id` 01–03 | IDs stay text. Read as numbers, `0100` would become `100`. |
| Times after midnight | trip 201: `24:40:00` to `25:12:00` | GTFS service-day times can go past `24:00:00`. |
| One-digit hour | trip 101, first stop: `8:00:00` | GTFS accepts `H:MM:SS` as well as `HH:MM:SS`. |
| Missing intermediate times | trip 102 at Birch Lane (`timepoint` 0) | Arrival and departure may be blank at stops that aren't timepoints. |
| Rows not in `stop_sequence` order | trip 151 | The order of stops comes from `stop_sequence`, never from the order of rows in the file. |
| Gaps in `stop_sequence` | trip 201: 10, 30, 40 | Sequence numbers must increase but don't have to be consecutive. |
| Non-ASCII text | route long names contain "–" (en dash) | Files are decoded as UTF-8. |
| Quoted field containing a comma | `routes.txt`, route 02 long name | CSV quoting is respected. |
| One-way service | the express runs 0100 → 0300 with no return trip | The reverse direction must not be invented. |
| A stop pair shared by two routes | 0300 → 0400 is served by trips 101 and 102 (route 01) and 201 (route 02) | Repeated connections must be combined, not overwritten. |

The last two cases matter for the network model in a later milestone; they're
included now so the sample doesn't have to change then.

## Expected row counts

Tests depend on these numbers. If you change the feed, update the tests and
this table in the same change.

| File | Rows |
|---|---|
| `stops.txt` | 5 |
| `routes.txt` | 3 |
| `trips.txt` | 6 |
| `stop_times.txt` | 19 |
| `agency.txt` | 1 |
| `calendar.txt` | 2 |
| `feed_info.txt` | 1 |

## Using the sample as a ZIP

RailPulse accepts a folder or a ZIP file. To try ZIP input, build an archive
with the `.txt` files at its top level, then summarize it:

```bash
python -c "import shutil; shutil.make_archive('data/raw/synthetic_gtfs', 'zip', 'data/sample/synthetic_gtfs')"
railpulse summary --feed data/raw/synthetic_gtfs.zip
```
