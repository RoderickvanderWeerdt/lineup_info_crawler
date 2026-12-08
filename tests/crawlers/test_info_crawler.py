from lineup_info_collector.crawlers.artist_matching import compare_names
from lineup_info_collector.crawlers.info_crawler import _choose_info
from lineup_info_collector.crawlers.musicbrainz import _retry_after_seconds, map_artist, select_artist


def test_compare_names_exact_match():
    assert compare_names("Foo Fighters", "Foo Fighters")


def test_compare_names_followed_by_suffix():
    assert compare_names("the beatles", "the beatles (followed by a solo career)")


def test_compare_names_normalizes_case_diacritics_and_whitespace():
    assert compare_names("Beyoncé", "  beyonce  ")


def test_compare_names_no_match():
    assert not compare_names("Foo Fighters", "Muse")


def test_compare_names_does_not_match_partial_name():
    assert not compare_names("abcd", "abcdefgh")


def test_select_musicbrainz_artist_requires_an_unambiguous_exact_match():
    artists = {
        "artists": [
            {"id": "one", "name": "The National"},
            {"id": "two", "name": "The National"},
        ]
    }

    assert select_artist(artists, "the national") is None


def test_map_musicbrainz_group_artist():
    artist = {
        "id": "artist-id",
        "name": "Example Band",
        "type": "Group",
        "life-span": {"begin": "2009-05-01"},
        "genres": [{"name": "indie rock"}, {"name": "alternative"}],
    }

    assert map_artist(artist, "Example Band", "https://festival/acts/example") == {
        "name": "Example Band",
        "activeDate": "2009 - Present",
        "genres": "indie rock;alternative",
        "styles": ";",
        "act_url": "https://festival/acts/example",
        "info_url": "https://musicbrainz.org/artist/artist-id",
    }


def test_map_musicbrainz_person_does_not_use_life_span():
    artist = {
        "id": "person-id",
        "name": "Example Person",
        "type": "Person",
        "life-span": {"begin": "1980-01-01", "end": "2020-01-01"},
    }

    assert map_artist(artist, "Example Person", "https://festival/acts/example")[
        "activeDate"
    ] == ";"


def test_map_musicbrainz_missing_fields_uses_sentinels_and_preserves_act_url():
    mapped = map_artist(
        {"id": "artist-id", "name": "Example Band", "type": "Group"},
        "Example Band",
        "https://festival/acts/example",
    )

    assert mapped["activeDate"] == ";"
    assert mapped["genres"] == ";"
    assert mapped["styles"] == ";"
    assert mapped["act_url"] == "https://festival/acts/example"


def test_choose_info_prefers_allmusic_and_uses_musicbrainz_as_fallback():
    allmusic = {"info_url": "https://allmusic.com/artist/example"}
    musicbrainz = {"info_url": "https://musicbrainz.org/artist/example"}

    assert _choose_info(allmusic, musicbrainz) is allmusic
    assert _choose_info(None, musicbrainz) is musicbrainz


def test_retry_after_seconds_honors_api_interval_and_invalid_values():
    assert _retry_after_seconds("2") == 2
    assert _retry_after_seconds("0") == 1
    assert _retry_after_seconds("invalid") == 1
