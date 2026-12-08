import json

from bs4 import BeautifulSoup

from ...params import CrawlParams
from ..devalue import unflatten
from ..utils import _get_soup
from .registry import register

_NUXT_DATA_SCRIPT_ID = "__NUXT_DATA__"


def parse_lowlands_style(soup: BeautifulSoup) -> str:
    """Parse backup styles from Lowlands act detail HTML.

    Args:
        soup: Parsed Lowlands act detail page HTML.

    Returns:
        The act's backup styles, or an empty string when unavailable.
    """
    p = soup.find("p", {"class": "act-detail__subtitle"})
    return p.text.strip() if p is not None else ""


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
    for link in soup.find_all("a", attrs={"class": "act-list-card"}):
        href = "https://www.lowlands.nl" + str(link.attrs["href"])
        h2 = link.find("h2", attrs={"class": "act-list-card__name"})
        if h2:
            hidden_span = h2.find("span", attrs={"class": "visually-hidden"})
            if hidden_span:
                name = hidden_span.text.strip()
                artists.append({"name": name, "link": href})
    return artists


def _find_act_entries(node: object, found: list[dict]) -> None:
    """Recursively collect dict nodes that look like an act (have `url` and `category`).

    The acts page embeds its data as a Nuxt payload whose exact top-level shape
    (which fetch keys hold headliners vs. regular acts) is an implementation
    detail that can shift between deploys, so we search for the act shape
    itself instead of hardcoding a path to it.
    """
    if isinstance(node, dict):
        if "url" in node and "category" in node:
            found.append(node)
            return
        for value in node.values():
            _find_act_entries(value, found)
    elif isinstance(node, list):
        for item in node:
            _find_act_entries(item, found)


def parse_lowlands_categories(soup: BeautifulSoup) -> dict[str, dict[str, str]]:
    """Parse Lowlands' embedded Nuxt payload for each act's program category and genres.

    Args:
        soup: The parsed acts page HTML (same page `parse_lowlands` reads).

    Returns:
        A mapping from act URL path (e.g. `"/acts/foo-fighters/"`) to
        `{"category": <title>, "genres": <comma-joined genre titles>}`. Acts
        without a resolvable category are omitted; an empty dict is returned
        if the payload script is missing or unparseable.
    """
    script = soup.find("script", id=_NUXT_DATA_SCRIPT_ID)
    if script is None or not script.string:
        return {}

    try:
        root = unflatten(json.loads(script.string))
    except (json.JSONDecodeError, IndexError, KeyError, TypeError):
        return {}

    entries: list[dict] = []
    _find_act_entries(root, entries)

    categories: dict[str, dict[str, str]] = {}
    for entry in entries:
        url = entry.get("url")
        category = entry.get("category")
        if not url or not isinstance(category, dict):
            continue
        title = category.get("title")
        if not title:
            continue
        genres = entry.get("genres") or []
        genre_names = ", ".join(genre["title"] for genre in genres if isinstance(genre, dict) and genre.get("title"))
        categories[url] = {"category": title, "genres": genre_names}
    return categories


@register("lowlands", default_url="https://lowlands.nl/acts/")
def crawl(params: CrawlParams) -> list[dict]:
    """Crawl Lowlands' lineup page and enrich its artists.

    Args:
        params: Crawl parameters containing the lineup page URL.

    Returns:
        Artist dictionaries containing name, link, backup styles, program
        group, and festival genre.
    """
    soup = _get_soup(params.url)
    artists = parse_lowlands(soup)
    categories = parse_lowlands_categories(soup)
    for artist in artists:
        artist["backup_styles"] = _get_lowlands_styles(artist["link"])
        act_path = artist["link"].removeprefix("https://www.lowlands.nl")
        info = categories.get(act_path, {})
        artist["program_group"] = info.get("category", "")
        artist["festival_genre"] = info.get("genres", "")
    return artists
