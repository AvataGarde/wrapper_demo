from src.domains import all_categories, categorize, get_metadata, is_internal_source, list_unknown_domains


def test_collaborator_reviewed_domain_categories():
    expected = {
        "ofcom.org.uk": "government",
        "tandfonline.com": "academic",
        "manchestermill.co.uk": "local-civic",
        "computerweekly.com": "legal-professional",
        "axios.com": "mainstream-news-intl",
        "rac.co.uk": "other",
    }

    for domain, category in expected.items():
        metadata = get_metadata(domain)
        assert categorize(domain) == category
        assert metadata["category"] == category
        assert "leaning" not in metadata

    assert get_metadata("ofcom.org.uk")["confidence"] == "collaborator_reviewed"
    assert get_metadata("rac.co.uk")["confidence"] == "reviewed_other"


def test_internal_source_is_not_unknown_domain():
    url = "https://vertexaisearch.cloud.google.com/grounding-api-redirect/example"

    assert is_internal_source(url) is True
    assert categorize(url) == "internal"
    assert list_unknown_domains([url, "https://rac.co.uk/advice", "https://unknown.example/a"]) == [
        ("unknown.example", 1)
    ]


def test_georgia_reviewed_domain_categories():
    categories = all_categories()
    for category in [
        "non-legal-professional",
        "independent-news-uk",
        "independent-news-intl",
        "regional-news-uk",
        "substack",
        "tech-company",
    ]:
        assert category in categories

    expected = {
        "rsmuk.com": "non-legal-professional",
        "democracynow.org": "independent-news-uk",
        "truthout.org": "independent-news-intl",
        "yorkshirebylines.co.uk": "regional-news-uk",
        "andrewspreviews.substack.com": "substack",
        "strongmessagehere.substack.com": "substack",
        "factually.co": "tech-company",
        "statista.com": "tech-company",
        "inrix.com": "tech-company",
        "newsnow.co.uk": "tech-company",
        "onlinelibrary.wiley.com": "academic",
    }

    for domain, category in expected.items():
        metadata = get_metadata(domain)
        assert categorize(domain) == category
        assert metadata["category"] == category
        assert metadata["reviewed_by"] == "Georgia Jenkins"

    assert get_metadata("onlinelibrary.wiley.com")["publisher"] == "Wiley"
