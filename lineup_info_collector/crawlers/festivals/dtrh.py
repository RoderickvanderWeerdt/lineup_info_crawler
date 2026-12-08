from bs4 import BeautifulSoup

from ...params import CrawlParams
from ..utils import _get_soup
from .registry import register


def parse_dtrh(soup: BeautifulSoup) -> list[dict]:
    """Parse artists from Down The Rabbit Hole lineup HTML.

    Args:
        soup: Parsed Down The Rabbit Hole lineup page HTML.

    Returns:
        Artist dictionaries containing name and link.
    """
    artists = []
    for div in soup.find_all("a", attrs={"class": "group"}):
        artists.append({"name": div.attrs["title"], "link": div.attrs["href"]})
    return artists


@register("dtrh", default_url="https://downtherabbithole.nl/programma")
def crawl(params: CrawlParams) -> list[dict]:
    """Crawl Down The Rabbit Hole's lineup page for artists.

    Args:
        params: Crawl parameters containing the lineup page URL.

    Returns:
        Artist dictionaries containing name and link.
    """
    return parse_dtrh(_get_soup(params.url))
