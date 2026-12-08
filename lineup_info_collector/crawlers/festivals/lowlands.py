from bs4 import BeautifulSoup

from ...params import CrawlParams
from ..utils import _get_soup
from .registry import register


def parse_lowlands_style(soup: BeautifulSoup) -> str:
    """Parse backup styles from Lowlands act detail HTML.

    Args:
        soup: Parsed Lowlands act detail page HTML.

    Returns:
        The act's backup styles, or an empty string when unavailable.
    """
    div = soup.find("h2", {"class": "act-detail__subtitle"})
    return div.text.strip() if div is not None else ""


def _get_lowlands_styles(url: str) -> str:
    """Fetch a Lowlands act detail page and parse its backup styles.

    Args:
        url: The act detail page URL.

    Returns:
        The act's backup styles, or an empty string when unavailable.
    """
    styles = parse_lowlands_style(_get_soup(url))
    if not styles:
        print(f"Act url not working: {url}")
    return styles


def parse_lowlands(soup: BeautifulSoup) -> list[dict]:
    """Parse artists from Lowlands lineup HTML.

    Args:
        soup: Parsed Lowlands lineup page HTML.

    Returns:
        Artist dictionaries containing name and link. Backup styles are added
        separately from each artist's detail page.
    """
    artists = []
    for div in soup.find_all("a", attrs={"class": "act-list-card__button"}):  # changed to 2026 terminology
        href = "https://www.lowlands.nl" + str(div.attrs["href"])
        artists.append({"name": div.text.strip(), "link": href})
    return artists


@register("lowlands", default_url="https://lowlands.nl/acts/")
def crawl(params: CrawlParams) -> list[dict]:
    """Crawl Lowlands' lineup page and enrich artists with backup styles.

    Args:
        params: Crawl parameters containing the lineup page URL.

    Returns:
        Artist dictionaries containing name, link, and backup styles.
    """
    artists = parse_lowlands(_get_soup(params.url))
    for artist in artists:
        artist["backup_styles"] = _get_lowlands_styles(artist["link"])
    return artists
