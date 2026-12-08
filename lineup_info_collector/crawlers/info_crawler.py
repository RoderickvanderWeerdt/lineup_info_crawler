from bs4 import BeautifulSoup, Tag
import requests
from unidecode import unidecode
from playwright.sync_api import sync_playwright

from .. import constants


def _fetch_search_soup(artist: str) -> BeautifulSoup | None:
    """Fetch AllMusic's artist search results page as HTML using Playwright to bypass Cloudflare."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
            page.goto(f"https://www.allmusic.com/search/artists/{artist}", timeout=30000)
            page.wait_for_load_state("networkidle", timeout=30000)
            html = page.content()
            browser.close()
        return BeautifulSoup(html, features="lxml")
    except Exception:
        return None


def _parse_info_url(soup: BeautifulSoup | None) -> str | None:
    """Parse AllMusic's search results HTML for the first matching artist's URL."""
    if soup is None:
        return None
    link = soup.find("a", href=lambda x: x and "/artist/" in str(x))
    return link.get("href") if link else None


def _find_info_url(artist):
    return _parse_info_url(_fetch_search_soup(artist))


def _compare_names(line_up_name, info_name) -> int | None:
    line_up_name = unidecode(line_up_name.lower())
    info_name = unidecode(info_name.lower()).replace(
        "&amp;", "&"
    )  # allmusic replaces & with &amp; (and so do LLM's apparently ;p)
    info_name = info_name[: info_name.find("(followed") - 1]
    info_name = info_name[: info_name.find("(be one of") - 1]
    print("info_name: '", info_name.strip(), "'")
    print("line_up_name: '", line_up_name, "'")
    if line_up_name == info_name.strip():
        return 1
    return None
    # else: #added else in case of unstripped line up name ##Removed else because it is too lacks
    #     return (' '+info_name.strip()).find(line_up_name) #offset ' ' so that when the line starts with the act name it will return 1 instead of 0


def _fetch_info_soup(info_url: str) -> BeautifulSoup:
    """Fetch an AllMusic artist page as HTML using Playwright to bypass Cloudflare."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
            page.goto(info_url, timeout=30000)
            page.wait_for_load_state("networkidle", timeout=30000)
            html = page.content()
            browser.close()
        return BeautifulSoup(html, features="lxml")
    except Exception as e:
        raise ConnectionError(f"Failed to fetch artist page at {info_url}: {e}") from e


def _parse_info(soup: BeautifulSoup) -> dict[str, str]:
    """Parse an AllMusic artist page HTML for name, active dates, genres, and styles."""
    name_tag = soup.find("h1", {"id": "artistName"})
    name = name_tag.text.strip() if isinstance(name_tag, Tag) else ""

    active_dates_tag = soup.find("div", {"class": "activeDates"})
    active_date = active_dates_tag.div.text.strip() if isinstance(active_dates_tag, Tag) else ""

    genres_tag = soup.find("div", {"class": "genre"})
    genres = [a.text for a in genres_tag.findAll("a")] if isinstance(genres_tag, Tag) else []

    styles_tag = soup.find("div", {"class": "styles"})
    styles = [a.text for a in styles_tag.findAll("a")] if isinstance(styles_tag, Tag) else []

    return {
        "name": name,
        "activeDate": active_date,
        "genres": ";".join(genres),
        "styles": ";".join(styles),
    }


def _get_info(act_name: str, info_url: str, act_url: str, verbose: bool) -> dict[str, str]:
    """Fetches and parses artist information from an AllMusic URL.

    If a valid AllMusic URL is provided, this function scrapes the page for the
    artist's active years, genres, and styles. It compares the found name with
    the act name to ensure correctness.

    Args:
        act_name (str): The name of the artist.
        info_url (str | None): The AllMusic URL for the artist. If None, default
            empty information is returned.
        act_url (str): The original URL for the act from the festival website.
        verbose (bool): If True, prints the scraped information.

    Returns:
        dict[str, str]: A dictionary containing the artist's information,
            including name, active dates, genres, styles, and URLs.

    Raises:
        ConnectionError: If the HTTP request to the AllMusic artist page fails.
    """
    if not info_url:
        return {
            "name": act_name,
            "activeDate": ";",
            "genres": ";",
            "styles": ";",
            "act_url": act_url,
            "info_url": ";",
        }

    parsed = _parse_info(_fetch_info_soup(info_url))

    if not _compare_names(act_name, parsed["name"]):
        print(f"INFO: Found information for '{parsed['name']}' did not match act name '{act_name}'.")
        return {
            "name": act_name,
            "activeDate": ";",
            "genres": ";",
            "styles": ";",
            "act_url": act_url,
            "info_url": info_url,
        }

    if verbose:
        print(f"{act_name:<40} | {parsed['activeDate']:<13} | {parsed['genres']:<28} |{parsed['styles']}")
    return {
        "name": act_name,
        "activeDate": parsed["activeDate"],
        "genres": parsed["genres"],
        "styles": parsed["styles"],
        "act_url": act_url,
        "info_url": info_url,
    }


def info_crawler(artists: list[dict], *, verbose: bool = False) -> list[dict]:
    all_info = []
    for artist in artists:
        info_url = _find_info_url(artist["name"])
        all_info.append(artist | _get_info(artist["name"], info_url, artist["link"], verbose))
    return all_info
