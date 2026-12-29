from rounding import inclusive

def test_boundary():
    assert inclusive(10)
    assert not inclusive(9)
