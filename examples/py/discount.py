#
# snapWONDERS Intent Lock — lock the intent of a function to its code
#
# Copyright (c) 2026 Golden Software Engineers Pty Ltd (snapWONDERS). MIT Licensed — see LICENSE.
# Author: Kenneth Springer @ snapWONDERS <kenneth@snapwonders.com> (https://kennethbspringer.au)
#

"""Example: the discount function from the article, plus a caller and a GST method."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'python'))
from intent_contracts import intent  # noqa: E402


@intent(
    intent='Discount rate for an order; never more than 30% in total, even for VIPs.',
    invariants=[
        'Result is between 0.0 and 0.30.',
        'A negative order total raises ValueError.',
        'VIP adds 0.05 on top of the volume discount.',
    ],
    ensures=lambda r, total, is_vip=False: 0.0 <= r <= 0.30,
    serves=['pricing#discount-cap'],
)
def discount_rate(order_total: float, is_vip: bool = False) -> float:
    """Docstrings and comments are not part of the code hash."""
    if order_total < 0:
        raise ValueError('order total cannot be negative')
    rate = 0.10 if order_total > 100 else 0.0
    if is_vip:
        rate += 0.05
    return min(rate, 0.30)


@intent(
    intent='Amount a customer pays for an order after discount.',
    invariants=['A customer always pays at least 70% of the order total.'],
    serves=['pricing#minimum-payment'],
)
def checkout_total(order_total: float, is_vip: bool = False) -> float:
    return round(order_total * (1 - discount_rate(order_total, is_vip)), 2)


class Gst:
    @intent(intent='GST component of a GST-inclusive Australian price (one eleventh).',
            invariants=['Rounded to the cent.', 'Never negative for a non-negative price.'])
    def component(self, inclusive_price: float) -> float:
        return round(inclusive_price / 11, 2)
