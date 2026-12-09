# Lineup Info Crawler

A project to crawl festival lineups, gather artist information, and save it to a CSV or return it directly.

## Features

* Crawling festival lineups from web pages.
* Enriching artist data from other sources.
* Exporting data to CSV.
* Providing functions to be used as a library.

## Installation

To set up the project, follow these steps:

1. Clone the repository:

    ```bash
    git clone https://github.com/your-username/lineup_info_crawler.git
    ```

2. Navigate to the project directory:

    ```bash
    cd lineup_info_crawler
    ```

3. Install the dependencies using `uv`:

    ```bash
    uv sync
    ```

## Usage

### As a script

You can run the crawler from the command line. Use `uv run main` and specify a festival configuration file from the `params` directory.

```bash
uv run main -- --festival-config params/dtrh_2025.yaml
```

### As a library

You can import and use the functions in your own Python scripts to get lineup data.

```python
from lineup_info_collector.crawlers.lineup_crawler import crawl_lineup
from lineup_info_collector.crawlers.info_crawler import get_artists_info

# Example of getting lineup data for a festival
lineup = crawl_lineup("params/dtrh_2025.yaml")
artists_info = get_artists_info(lineup)

for artist in artists_info:
    print(artist)

```

### Artist metadata

The crawler uses MusicBrainz for artist metadata. Exact normalized name matches
are required; ambiguous names and provider failures retain the existing `";"`
missing-value sentinel and do not stop the rest of the lineup. MusicBrainz genres
populate `genres`; `styles` stays blank because MusicBrainz tags are not an
equivalent field. Group life spans may populate `activeDate`, but person life
spans do not. `info_url` points to the matched MusicBrainz artist page.

MusicBrainz permits at most one request per second. The crawler therefore shares
one rate-limited client across the complete lineup, covering both the search and
detail request for every artist. Transient `503` responses are retried once using
the server's `Retry-After` value. Requests also use a descriptive User-Agent.
The public service is free for non-commercial use; check MusicBrainz commercial
terms before commercial deployment. Existing CSV rows are not refreshed
automatically.

## Configuration

The `.yaml` files in the `params` directory are used to configure the crawler for different festivals. Each file contains parameters such as the festival name, URL to the lineup page, and CSS selectors to identify artist names on the page.