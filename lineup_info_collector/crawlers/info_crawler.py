import html
import re
import time
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag
import requests
from unidecode import unidecode

from lineup_info_collector import constants

_LUCENE_SPECIAL_CHARACTERS = r'+-&|!(){}[]^"~*?:\/'


class _AllMusicRequestError(ConnectionError):
    """Represent an AllMusic request failure and whether it was a block."""

    def __init__(self, message: str, *, blocked: bool = False) -> None:
        """Create an AllMusic request error.

        Args:
            message: Description of the failed request.
            blocked: Whether the failure indicates a run-wide provider block.
        """
        super().__init__(message)
        self.blocked = blocked


def _empty_info(act_name: str, act_url: str) -> dict[str, str]:
    """Build the existing missing-value record for an artist.

    Args:
        act_name: Original lineup artist name.
        act_url: Original lineup artist URL.

    Returns:
        A metadata record populated with the project's missing-value sentinel.
    """
    return {
        "name": act_name,
        "activeDate": ";",
        "genres": ";",
        "styles": ";",
        "act_url": act_url,
        "info_url": ";",
    }


def _normalize_name(name: str) -> str:
    """Normalize an artist name for exact provider matching.

    Args:
        name: Artist name returned by a provider or lineup page.

    Returns:
        A case-folded, diacritic-free, whitespace-normalized name.
    """
    normalized = html.unescape(unidecode(name)).casefold()
    for suffix in ("(followed", "(be one of"):
        normalized = normalized.split(suffix, maxsplit=1)[0]
    return re.sub(r"\s+", " ", normalized).strip()


def _compare_names(line_up_name: str, info_name: str) -> bool:
    """Compare two artist names using exact normalized equality.

    Args:
        line_up_name: Artist name from the festival lineup.
        info_name: Artist name returned by a metadata provider.

    Returns:
        Whether both names normalize to the same value.
    """
    return _normalize_name(line_up_name) == _normalize_name(info_name)


def _fetch_search_soup(artist: str) -> BeautifulSoup:
    """Fetch AllMusic's artist search results page as HTML.

    Args:
        artist: Artist name used in the AllMusic search URL.

    Returns:
        Parsed AllMusic search HTML.

    Raises:
        _AllMusicRequestError: If the request fails or returns an error.
    """
    try:
        response = requests.get(
            "https://www.allmusic.com/search/artists/" + artist,
            headers=constants.HEADERS,
            timeout=constants.REQUEST_TIMEOUT,
        )
    except requests.exceptions.RequestException as error:
        message = f"Failed to search AllMusic for {artist}: {error}"
        raise _AllMusicRequestError(message) from error
    if "cf-mitigated" in response.headers:
        raise _AllMusicRequestError("AllMusic returned a Cloudflare challenge", blocked=True)
    try:
        response.raise_for_status()
    except requests.exceptions.RequestException as error:
        message = f"AllMusic search failed for {artist}: {error}"
        raise _AllMusicRequestError(message) from error
    return BeautifulSoup(response.text, features="lxml")


def _find_info_url(artist: str) -> str | None:
    """Find a name-matched AllMusic artist URL.

    Args:
        artist: Artist name from the festival lineup.

    Returns:
        A matched AllMusic URL, or None when no safe result exists.

    Raises:
        _AllMusicRequestError: If the search request fails.
    """
    soup = _fetch_search_soup(artist)
    for div in soup.find_all("div", {"class": "artist"}):
        link = div.find("a", href=True)
        if not isinstance(link, Tag):
            continue
        found_name = link.get_text(" ", strip=True)
        if found_name and _compare_names(artist, found_name):
            return urljoin("https://www.allmusic.com", str(link["href"]))
    return None


def _fetch_info_soup(info_url: str) -> BeautifulSoup:
    """Fetch an AllMusic artist page as HTML.

    Args:
        info_url: AllMusic artist page URL.

    Returns:
        Parsed AllMusic artist HTML.

    Raises:
        _AllMusicRequestError: If the request fails or returns an error.
    """
    try:
        response = requests.get(info_url, headers=constants.HEADERS, timeout=constants.REQUEST_TIMEOUT)
    except requests.exceptions.RequestException as error:
        message = f"Failed to fetch artist page at {info_url}: {error}"
        raise _AllMusicRequestError(message) from error
    if "cf-mitigated" in response.headers:
        raise _AllMusicRequestError("AllMusic returned a Cloudflare challenge", blocked=True)
    try:
        response.raise_for_status()
    except requests.exceptions.RequestException as error:
        message = f"AllMusic artist page failed at {info_url}: {error}"
        raise _AllMusicRequestError(message) from error
    return BeautifulSoup(response.text, features="lxml")


def _parse_info(soup: BeautifulSoup) -> dict[str, str]:
    """Parse an AllMusic page into name, dates, genres, and styles.

    Args:
        soup: Parsed AllMusic artist page HTML.

    Returns:
        The fields extracted from the artist page.
    """
    name_tag = soup.find("h1", {"id": "artistName"})
    name = name_tag.text.strip() if isinstance(name_tag, Tag) else ""

    active_dates_tag = soup.find("div", {"class": "activeDates"})
    active_date_tag = active_dates_tag.find("div") if isinstance(active_dates_tag, Tag) else None
    active_date = active_date_tag.text.strip() if isinstance(active_date_tag, Tag) else ""

    genres_tag = soup.find("div", {"class": "genre"})
    genres = [a.text for a in genres_tag.find_all("a")] if isinstance(genres_tag, Tag) else []

    styles_tag = soup.find("div", {"class": "styles"})
    styles = [a.text for a in styles_tag.find_all("a")] if isinstance(styles_tag, Tag) else []

    return {
        "name": name,
        "activeDate": active_date,
        "genres": ";".join(genres),
        "styles": ";".join(styles),
    }


def _get_info(
    act_name: str, info_url: str | None, act_url: str, *, verbose: bool
) -> dict[str, str] | None:
    """Fetch a validated AllMusic record.

    Args:
        act_name: Artist name from the festival lineup.
        info_url: Candidate AllMusic artist URL.
        act_url: Original festival artist URL.
        verbose: Whether to print the parsed metadata.

    Returns:
        A validated AllMusic record, or None when it is not usable.
    """
    if not info_url:
        return None

    parsed = _parse_info(_fetch_info_soup(info_url))
    if not _compare_names(act_name, parsed["name"]):
        print(  # noqa: T201
            f"INFO: Found information for '{parsed['name']}' did not match act name '{act_name}'."
        )
        return None

    if verbose:
        print(  # noqa: T201
            f"{act_name:<40} | {parsed['activeDate']:<13} | "
            f"{parsed['genres']:<28} |{parsed['styles']}"
        )
    return {
        "name": act_name,
        "activeDate": parsed["activeDate"] or ";",
        "genres": parsed["genres"] or ";",
        "styles": parsed["styles"] or ";",
        "act_url": act_url,
        "info_url": info_url,
    }


def _escape_musicbrainz_query(value: str) -> str:
    """Escape a user-supplied value for MusicBrainz Lucene syntax.

    Args:
        value: Artist name used in a MusicBrainz search query.

    Returns:
        The value with Lucene-special characters escaped.
    """
    return "".join("\\" + char if char in _LUCENE_SPECIAL_CHARACTERS else char for char in value)


def _select_musicbrainz_artist(search_data: dict, lineup_name: str) -> dict | None:
    """Select one exact, unambiguous MusicBrainz search result.

    Args:
        search_data: Decoded MusicBrainz artist search response.
        lineup_name: Artist name from the festival lineup.

    Returns:
        The single matching artist result, or None when no safe match exists.
    """
    if not isinstance(search_data.get("artists"), list):
        return None
    exact_matches = [
        artist
        for artist in search_data.get("artists", [])
        if isinstance(artist, dict)
        and isinstance(artist.get("id"), str)
        and isinstance(artist.get("name"), str)
        and _compare_names(lineup_name, artist["name"])
    ]
    ids = {artist["id"] for artist in exact_matches}
    return exact_matches[0] if len(ids) == 1 else None


def _year(date: str | None) -> str | None:
    """Extract a four-digit year from a MusicBrainz date.

    Args:
        date: MusicBrainz ISO-like date string.

    Returns:
        The date's year, or None when it is unavailable or invalid.
    """
    if not date:
        return None
    year = date[:4]
    return year if year.isdigit() else None


def _map_musicbrainz_artist(artist: dict, act_name: str, act_url: str) -> dict[str, str]:
    """Map a MusicBrainz artist response to the crawler output shape.

    Args:
        artist: Decoded MusicBrainz artist lookup response.
        act_name: Original lineup artist name.
        act_url: Original festival artist URL.

    Returns:
        A crawler-compatible metadata record.
    """
    active_date = ";"
    if artist.get("type") == "Group" and isinstance(artist.get("life-span"), dict):
        life_span = artist["life-span"]
        begin = _year(life_span.get("begin"))
        end = _year(life_span.get("end"))
        if begin:
            active_date = f"{begin} - {end or 'Present'}"

    raw_genres = artist.get("genres", [])
    genres = (
        [
            genre["name"]
            for genre in raw_genres
            if isinstance(genre, dict) and isinstance(genre.get("name"), str)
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
        "info_url": f"https://musicbrainz.org/artist/{artist['id']}",
    }


def _retry_after_seconds(value: str | None) -> float:
    """Parse a retry delay while preserving the API request interval.

    Args:
        value: Retry-After header value in seconds.

    Returns:
        A delay of at least the configured MusicBrainz request interval.
    """
    try:
        return max(float(value or 0), constants.MUSICBRAINZ_REQUEST_INTERVAL)
    except ValueError:
        return constants.MUSICBRAINZ_REQUEST_INTERVAL


class _MusicBrainzClient:
    """Rate-limited client for the MusicBrainz artist API."""

    def __init__(self) -> None:
        """Create a client with no previous request timestamp."""
        self._last_request_at: float | None = None

    def _get(self, path: str, params: dict[str, str | int]) -> dict:
        """Fetch and decode one MusicBrainz JSON response.

        Args:
            path: API path below the MusicBrainz API root.
            params: Query parameters for the request.

        Returns:
            The decoded JSON object.

        Raises:
            ConnectionError: If the request fails.
            TypeError: If the response is not a JSON object.
            ValueError: If the response is not valid JSON.
        """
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
        if not isinstance(data, dict):
            message = f"MusicBrainz returned an unexpected response for {path}"
            raise TypeError(message)
        return data

    def get_info(self, act_name: str, act_url: str) -> dict[str, str] | None:
        """Search for and map one exact MusicBrainz artist match.

        Args:
            act_name: Artist name from the festival lineup.
            act_url: Original festival artist URL.

        Returns:
            A crawler-compatible MusicBrainz record, or None without a safe match.
        """
        search_data = self._get(
            "artist",
            {
                "query": f'artist:"{_escape_musicbrainz_query(act_name)}"',
                "limit": constants.MUSICBRAINZ_RESULT_LIMIT,
                "fmt": "json",
            },
        )
        selected = _select_musicbrainz_artist(search_data, act_name)
        if selected is None:
            return None
        detail = self._get(
            f"artist/{selected['id']}",
            {"inc": "genres", "fmt": "json"},
        )
        if not isinstance(detail.get("id"), str) or not isinstance(detail.get("name"), str):
            return None
        return _map_musicbrainz_artist(detail, act_name, act_url)


def _get_musicbrainz_info(
    client: _MusicBrainzClient, act_name: str, act_url: str
) -> dict[str, str] | None:
    """Get MusicBrainz metadata while isolating provider failures.

    Args:
        client: Rate-limited MusicBrainz client.
        act_name: Artist name from the festival lineup.
        act_url: Original festival artist URL.

    Returns:
        A MusicBrainz record, or None when the provider response is unusable.
    """
    try:
        return client.get_info(act_name, act_url)
    except (ConnectionError, TypeError, ValueError) as error:
        print(  # noqa: T201
            f"INFO: MusicBrainz lookup failed for '{act_name}': {error}"
        )
        return None


def _choose_info(
    allmusic_info: dict[str, str] | None, musicbrainz_info: dict[str, str] | None
) -> dict[str, str] | None:
    """Choose AllMusic metadata before MusicBrainz metadata.

    Args:
        allmusic_info: Validated AllMusic record, if available.
        musicbrainz_info: Validated MusicBrainz record, if available.

    Returns:
        The preferred provider record, or None when both are missing.
    """
    return allmusic_info or musicbrainz_info


def info_crawler(artists: list[dict[str, str]], verbose: bool) -> list[dict[str, str]]:  # noqa: FBT001
    """Enrich lineup artists, preferring AllMusic and falling back to MusicBrainz.

    Args:
        artists: Artist records from the festival lineup crawler.
        verbose: Whether to print successfully parsed AllMusic metadata.

    Returns:
        The original lineup records enriched with compatible metadata fields.
    """
    all_info = []
    musicbrainz = _MusicBrainzClient()
    allmusic_blocked = False
    for artist in artists:
        act_name = artist["name"]
        act_url = artist["link"]
        allmusic_info = None
        if not allmusic_blocked:
            try:
                info_url = _find_info_url(act_name)
                allmusic_info = _get_info(act_name, info_url, act_url, verbose=verbose)
            except _AllMusicRequestError as error:
                allmusic_blocked = error.blocked
                print(  # noqa: T201
                    f"INFO: AllMusic lookup failed for '{act_name}': {error}"
                )
        musicbrainz_info = (
            _get_musicbrainz_info(musicbrainz, act_name, act_url)
            if allmusic_info is None
            else None
        )
        info = _choose_info(allmusic_info, musicbrainz_info)
        all_info.append(artist | (info or _empty_info(act_name, act_url)))
    return all_info
