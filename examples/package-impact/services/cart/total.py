from libs.rates.tax import tax


def total(cents):
    return cents + tax(cents)
