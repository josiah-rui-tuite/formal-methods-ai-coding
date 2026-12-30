from pricing import pay


def test_discount_and_coupon():
    assert pay(3000, 500) == 2200


def test_without_coupon():
    assert pay(3000, 0) == 2700


def test_discount_is_rounded_down():
    assert pay(1999, 0) == 1800
