from lineup_info_collector.crawlers.festivals.pinkpop import parse_pinkpop


def test_parse_pinkpop(load_fixture):
    soup = load_fixture("pinkpop.html")
    assert parse_pinkpop(soup) == [
        {
            "name": "blink-182",
            "link": "https://www.pinkpop.nl/line-up/blink-182/",
            "day": "Zondag",
        },
        {
            "name": "Mumford & Sons",
            "link": "https://www.pinkpop.nl/line-up/mumford-sons/",
            "day": "Vrijdag",
        },
    ]
