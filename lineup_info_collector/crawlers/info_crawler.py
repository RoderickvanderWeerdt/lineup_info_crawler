from lineup_info_collector.crawlers.musicbrainz import Client, get_info


def _empty_info(act_name: str, act_url: str) -> dict[str, str]:
    """Build the existing missing-value record for an artist."""
    return {
        "name": act_name,
        "activeDate": ";",
        "genres": ";",
        "styles": ";",
        "act_url": act_url,
        "info_url": ";",
    }


def info_crawler(artists: list[dict[str, str]], verbose: bool) -> list[dict[str, str]]:  # noqa: ARG001, FBT001
    """Enrich lineup artists with MusicBrainz metadata."""
    client = Client()
    return [
        artist
        | (
            get_info(client, artist["name"], artist["link"])
            or _empty_info(artist["name"], artist["link"])
        )
        for artist in artists
    ]
