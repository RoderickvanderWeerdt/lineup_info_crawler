import time
from typing import TypeGuard

import requests

from lineup_info_collector import constants
from lineup_info_collector.crawlers.artist_matching import compare_names

_LUCENE_SPECIAL_CHARACTERS = r'+-&|!(){}[]^"~*?:\/'

type JsonObject = dict[str, object]
type ArtistInfo = dict[str, str]


def _is_json_object(value: object) -> TypeGuard[JsonObject]:
    """Validate a JSON object and narrow matching values to `JsonObject`.

    `TypeGuard` lets the type checker treat `value` as `dict[str, object]`
    after this runtime check succeeds.
    """
    return isinstance(value, dict) and all(isinstance(key, str) for key in value)


def escape_query(value: str) -> str:
    """Escape a user-supplied value for MusicBrainz Lucene syntax."""
    return "".join("\\" + char if char in _LUCENE_SPECIAL_CHARACTERS else char for char in value)


def select_artist(search_data: JsonObject, lineup_name: str) -> JsonObject | None:
    """Select one exact, unambiguous MusicBrainz search result."""
    artists = search_data.get("artists")
    if not isinstance(artists, list):
        return None
    exact_matches: dict[str, JsonObject] = {}
    for artist in artists:
        if not _is_json_object(artist):
            continue
        artist_id = artist.get("id")
        artist_name = artist.get("name")
        if (
            isinstance(artist_id, str)
            and isinstance(artist_name, str)
            and compare_names(lineup_name, artist_name)
        ):
            exact_matches[artist_id] = artist
    return next(iter(exact_matches.values())) if len(exact_matches) == 1 else None


def _year(date: object) -> str | None:
    """Extract a four-digit year from a MusicBrainz date."""
    if not isinstance(date, str):
        return None
    year = date[:4]
    return year if year.isdigit() else None


def map_artist(
    artist: JsonObject, act_name: str, act_url: str
) -> ArtistInfo:
    """Map a MusicBrainz artist response to the crawler output shape."""
    artist_id = artist.get("id")
    if not isinstance(artist_id, str):
        raise TypeError("MusicBrainz artist is missing a valid ID")

    active_date = ";"
    life_span = artist.get("life-span")
    if artist.get("type") == "Group" and _is_json_object(life_span):
        begin = _year(life_span.get("begin"))
        end = _year(life_span.get("end"))
        if begin:
            active_date = f"{begin} - {end or 'Present'}"

    raw_genres = artist.get("genres", [])
    genres = (
        [
            name
            for value in raw_genres
            if _is_json_object(value)
            and isinstance(name := value.get("name"), str)
        ]
        if isinstance(raw_genres, list)
        else []
    )
    return {
        "name": act_name,
        "activeDate": active_date,
        "genres": ";".join(genres) or ";",
        "styles": ";",
        "act_url": act_url,
        "info_url": f"https://musicbrainz.org/artist/{artist_id}",
    }


def _retry_after_seconds(value: str | None) -> float:
    """Parse a retry delay while preserving the MusicBrainz request interval."""
    try:
        return max(float(value or 0), constants.MUSICBRAINZ_REQUEST_INTERVAL)
    except ValueError:
        return constants.MUSICBRAINZ_REQUEST_INTERVAL


class Client:
    """Rate-limit MusicBrainz requests across the complete lineup crawl.

    MusicBrainz permits at most one request per second. A shared client retains
    the previous request time so both calls per artist and calls between artists
    respect that limit. Transient 503 responses are retried once using the
    server's `Retry-After` header.
    """

    def __init__(self) -> None:
        """Create a client with no previous request timestamp."""
        self._last_request_at: float | None = None

    def _get(self, path: str, params: dict[str, str | int]) -> JsonObject:
        """Fetch and decode one MusicBrainz JSON response."""
        if self._last_request_at is not None:
            wait = constants.MUSICBRAINZ_REQUEST_INTERVAL - (
                time.monotonic() - self._last_request_at
            )
            if wait > 0:
                time.sleep(wait)
        self._last_request_at = time.monotonic()
        try:
            response = None
            for attempt in range(2):
                response = requests.get(
                    f"{constants.MUSICBRAINZ_API_URL}/{path}",
                    headers=constants.MUSICBRAINZ_HEADERS,
                    params=params,
                    timeout=constants.REQUEST_TIMEOUT,
                )
                if response.status_code != 503 or attempt == 1:
                    break
                time.sleep(_retry_after_seconds(response.headers.get("Retry-After")))
                self._last_request_at = time.monotonic()
            if response is None:
                raise RuntimeError("MusicBrainz request did not produce a response")
            response.raise_for_status()
            data = response.json()
        except requests.exceptions.RequestException as error:
            message = f"MusicBrainz request failed for {path}: {error}"
            raise ConnectionError(message) from error
        except ValueError as error:
            message = f"MusicBrainz returned malformed JSON for {path}"
            raise ValueError(message) from error
        if not _is_json_object(data):
            message = f"MusicBrainz returned an unexpected response for {path}"
            raise TypeError(message)
        return data

    def get_info(self, act_name: str, act_url: str) -> ArtistInfo | None:
        """Search for and map one exact MusicBrainz artist match."""
        search_data = self._get(
            "artist",
            {
                "query": f'artist:"{escape_query(act_name)}"',
                "limit": constants.MUSICBRAINZ_RESULT_LIMIT,
                "fmt": "json",
            },
        )
        selected = select_artist(search_data, act_name)
        if selected is None:
            return None
        detail = self._get(f"artist/{selected['id']}", {"inc": "genres", "fmt": "json"})
        if not isinstance(detail.get("id"), str) or not isinstance(detail.get("name"), str):
            return None
        return map_artist(detail, act_name, act_url)


def get_info(client: Client, act_name: str, act_url: str) -> ArtistInfo | None:
    """Get MusicBrainz metadata while isolating provider failures."""
    try:
        return client.get_info(act_name, act_url)
    except (ConnectionError, TypeError, ValueError) as error:
        print(f"INFO: MusicBrainz lookup failed for '{act_name}': {error}")  # noqa: T201
        return None
