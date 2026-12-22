#
# snapWONDERS Intent Lock — lock the intent of a function to its code
#
# Copyright (c) 2026 Golden Software Engineers Pty Ltd (snapWONDERS). MIT Licensed — see LICENSE.
# Author: Kenneth Springer @ snapWONDERS <kenneth@snapwonders.com> (https://kennethbspringer.au)
#

"""Ordinary unit tests for the example, the kind most projects have.
They pass with the cap at 0.30, and they still pass if the cap is changed to 0.35,
because no normal order reaches the cap. That is the gap the fingerprint covers."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from discount import discount_rate, checkout_total  # noqa: E402


class DiscountTest(unittest.TestCase):
    def test_small_order_has_no_discount(self):
        self.assertEqual(discount_rate(50), 0.0)

    def test_large_order_gets_ten_percent(self):
        self.assertAlmostEqual(discount_rate(150), 0.10)

    def test_vip_adds_five_percent(self):
        self.assertAlmostEqual(discount_rate(150, True), 0.15)

    def test_negative_total_is_rejected(self):
        with self.assertRaises(ValueError):
            discount_rate(-1)

    def test_checkout_total(self):
        self.assertEqual(checkout_total(200, True), 170.0)


if __name__ == '__main__':
    unittest.main()
