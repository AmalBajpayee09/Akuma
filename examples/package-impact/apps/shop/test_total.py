from services.cart.total import total


def test_total():
    assert total(100) == 110
