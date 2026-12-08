from bs4 import BeautifulSoup, Tag

from ...params import CrawlParams
from ..utils import _get_soup
from .registry import COLUMNS_WITH_DAY, register


def parse_pinkpop(soup: BeautifulSoup) -> list[dict]:
    """Parse artists from Pinkpop lineup HTML.

    Args:
        soup: Parsed Pinkpop lineup page HTML.

    Returns:
        Artist dictionaries containing name, link, and day.
    """
    artists = []
    for div in soup.find_all("a", attrs={"data-day": ["friday", "saturday", "sunday"]}):
        text = div.text.strip()
        name_tag = div.find("h3", class_="teaser-title")
        date_tag = div.find("h5", class_="teaser-title")

        artist_name = name_tag.get_text(strip=True) if isinstance(name_tag, Tag) else text.partition("juni")[2].strip()
        artist_day = (
            date_tag.get_text(strip=True).split(maxsplit=1)[0]
            if isinstance(date_tag, Tag)
            else text.split(maxsplit=1)[0]
        )
        artists.append({"name": artist_name, "link": str(div.attrs["href"]), "day": artist_day})
    return artists


@register(
    "pinkpop",
    default_url="https://www.pinkpop.nl/programma",
    default_columns=COLUMNS_WITH_DAY,
)
def crawl(params: CrawlParams) -> list[dict]:
    """Crawl Pinkpop's lineup page for artists.

    Args:
        params: Crawl parameters containing the lineup page URL.

    Returns:
        Artist dictionaries containing name, link, and day.
    """
    return parse_pinkpop(_get_soup(params.url))
