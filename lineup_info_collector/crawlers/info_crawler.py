from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag
import requests

from lineup_info_collector import constants
from lineup_info_collector.crawlers.artist_matching import compare_names
from lineup_info_collector.crawlers.musicbrainz import Client, get_info as get_musicbrainz_info


class _AllMusicRequestError(ConnectionError):
    """Represent an AllMusic request failure and whether it was a block."""

    def __init__(self, message: str, *, blocked: bool = False) -> None:
        """Create an AllMusic request error."""
        super().__init__(message)
        self.blocked = blocked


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


def _compare_names(line_up_name: str, info_name: str) -> bool:
    """Compare two artist names using exact normalized equality."""
    return compare_names(line_up_name, info_name)


def _fetch_search_soup(artist: str) -> BeautifulSoup:
    """Fetch AllMusic's artist search results page as HTML."""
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
    """Find a name-matched AllMusic artist URL."""
    soup = _fetch_search_soup(artist)
    for div in soup.find_all("div", {"class": "artist"}):
        link = div.find("a", href=True)
        if isinstance(link, Tag) and _compare_names(artist, link.get_text(" ", strip=True)):
            return urljoin("https://www.allmusic.com", str(link["href"]))
    return None


def _fetch_info_soup(info_url: str) -> BeautifulSoup:
    """Fetch an AllMusic artist page as HTML."""
    try:
        response = requests.get(
            info_url,
            headers=constants.HEADERS,
            timeout=constants.REQUEST_TIMEOUT,
        )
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
    """Parse an AllMusic page into the crawler's metadata fields."""
    name_tag = soup.find("h1", {"id": "artistName"})
    active_dates_tag = soup.find("div", {"class": "activeDates"})
    active_date_tag = active_dates_tag.find("div") if isinstance(active_dates_tag, Tag) else None
    genres_tag = soup.find("div", {"class": "genre"})
    styles_tag = soup.find("div", {"class": "styles"})
    return {
        "name": name_tag.text.strip() if isinstance(name_tag, Tag) else "",
        "activeDate": active_date_tag.text.strip() if isinstance(active_date_tag, Tag) else "",
        "genres": ";".join(a.text for a in genres_tag.find_all("a"))
        if isinstance(genres_tag, Tag)
        else "",
        "styles": ";".join(a.text for a in styles_tag.find_all("a"))
        if isinstance(styles_tag, Tag)
        else "",
    }


def _get_info(
    act_name: str, info_url: str | None, act_url: str, *, verbose: bool
) -> dict[str, str] | None:
    """Fetch a validated AllMusic record."""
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


def _choose_info(
    allmusic_info: dict[str, str] | None, musicbrainz_info: dict[str, str] | None
) -> dict[str, str] | None:
    """Choose AllMusic metadata before MusicBrainz metadata."""
    return allmusic_info or musicbrainz_info


def info_crawler(artists: list[dict[str, str]], verbose: bool) -> list[dict[str, str]]:  # noqa: FBT001
    """Enrich lineup artists, preferring AllMusic and falling back to MusicBrainz."""
    all_info = []
    musicbrainz = Client()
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
                print(f"INFO: AllMusic lookup failed for '{act_name}': {error}")  # noqa: T201
        musicbrainz_info = (
            get_musicbrainz_info(musicbrainz, act_name, act_url)
            if allmusic_info is None
            else None
        )
        all_info.append(artist | (_choose_info(allmusic_info, musicbrainz_info) or _empty_info(act_name, act_url)))
    return all_info
