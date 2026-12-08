from lineup_info_collector.crawlers.info_crawler import _compare_names


def test_compare_names_exact_match():
    assert _compare_names("Foo Fighters", "Foo Fighters")


def test_compare_names_followed_by_suffix():
    assert _compare_names("the beatles", "the beatles (followed by a solo career)")


def test_compare_names_no_match():
    assert not _compare_names("Foo Fighters", "Muse")


def test_compare_names_does_not_match_partial_name():
    assert not _compare_names("abcd", "abcdefgh")
