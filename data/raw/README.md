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

## Candidate railway feed: Caltrain

Caltrain runs commuter rail on the San Francisco Peninsula. Its official
download page and terms were read on 2026-11-16. The feed was downloaded and
run locally on 2026-11-23, and validation found no problems. The development
log records only summary figures from that run.

- **Official page:** <https://www.caltrain.com/developer-resources>
- **Download link given on that page:**
  <https://data.trilliumtransit.com/gtfs/caltrain-ca-us/caltrain-ca-us.zip>.
  It is hosted by Trillium, a third party, not on caltrain.com. The page
  doesn't state the file size, how often the feed is updated or which dates it
  covers.
- **Terms, as summarized from that page (read them yourself before
  downloading):**
  - Accessing the GTFS file means agreeing to Caltrain's
    [Terms of Use](https://www.caltrain.com/terms-of-use).
  - A Developer License Agreement on the same page grants limited, revocable
    rights to use, reproduce and redistribute the data. It provides the data
    as is, without warranty, and says the agreement can be changed or revoked
    at any time.
  - Caltrain's logo, system map and trademarks may not be used with the data
    without approval.
  - The general Terms of Use limit commercial use and derivative use of the
    website's contents. The page doesn't say how they combine with the
    developer licence.
- **RailPulse's decision:** the terms don't clearly allow republishing the
  data. The raw feed and data files derived from it, such as processed tables
  and the node and edge CSVs, are therefore not committed.

  On 2026-11-30 the project owner decided to publish analysis results:
  - the network and centrality figures in `docs/figures/caltrain_*.png`;
  - summary figures in the README.

  Each carries the data credit and a statement that RailPulse isn't
  affiliated with Caltrain. Caltrain's logo and system map aren't used.

To use it:

1. Open the official page and read the terms.
2. Download the ZIP from the link on that page and save it as
   `data/raw/caltrain-ca-us.zip`.
3. Write down the download date and the terms in `data/raw/NOTES.md`.
4. Run `railpulse summary --feed data/raw/caltrain-ca-us.zip`.

Otherwise, use the synthetic sample in `data/sample/synthetic_gtfs/` or a feed
you have checked yourself.

## Try it

```bash
railpulse summary --feed data/raw/feed.zip
```
