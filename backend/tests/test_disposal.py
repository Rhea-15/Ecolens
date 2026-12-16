from app.disposal import search_facilities


def test_filters_by_category():
    res = search_facilities("", "Batteries")
    assert len(res) >= 1
    assert all(
        not f["accepts"] or "batteries" in [a.lower() for a in f["accepts"]]
        for f in res
    )


def test_filters_by_location_text():
    res = search_facilities("Vashi", "All items")
    assert len(res) >= 1 and any("Vashi" in f["name"] for f in res)


def test_filters_by_nearby_suburb():
    res = search_facilities("Andheri", "All items")
    assert len(res) >= 1 and any("Mumbai" in f["city"] for f in res)


def test_sorts_nearest_first_with_coordinates():
    # Near Andheri East (19.1159, 72.8542): Andheri East facilities should come before Vashi/Charkop
    res = search_facilities("Andheri", "All items", lat=19.1159, lon=72.8542)
    assert len(res) >= 2
    distances = [f["distance_km"] for f in res]
    assert distances == sorted(distances)
    assert "Andheri East" in res[0]["name"]


def test_sorts_nearest_first_from_vashi():
    # Near Vashi (19.0632, 72.9988): Vashi facility should be closest
    res = search_facilities("Vashi", "All items", lat=19.0632, lon=72.9988)
    assert len(res) >= 2
    distances = [f["distance_km"] for f in res]
    assert distances == sorted(distances)
    assert "Vashi" in res[0]["name"]


def test_no_match_returns_empty():
    assert search_facilities("zzzz-nowhere", "All items") == []
