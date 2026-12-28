from pricing import ships_free


def test_boundary():
    assert ships_free(500)


def test_below():
    assert not ships_free(499)
