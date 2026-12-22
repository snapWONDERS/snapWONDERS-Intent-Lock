//
// snapWONDERS Intent Lock — lock the intent of a function to its code
//
// Copyright (c) 2026 Golden Software Engineers Pty Ltd (snapWONDERS). MIT Licensed — see LICENSE.
// Author: Kenneth Springer @ snapWONDERS <kenneth@snapwonders.com> (https://kennethbspringer.au)
//

import { intent } from '../../typescript/intent';

export class Pricing {
  @intent({
    intent: 'Discount rate for an order; never more than 30% in total, even for VIPs.',
    invariants: ['Result is between 0.0 and 0.30.', 'VIP adds 0.05 on top of the volume discount.'],
    serves: ['pricing#discount-cap'],
  })
  static discountRate(orderTotal: number, isVip = false): number {
    if (orderTotal < 0) throw new RangeError('order total cannot be negative');
    let rate = orderTotal > 100 ? 0.10 : 0.0;
    if (isVip) rate += 0.05;
    return Math.min(rate, 0.30);
  }

  @intent({
    intent: 'Amount a customer pays for an order after discount.',
    invariants: ['A customer always pays at least 70% of the order total.'],
    serves: ['pricing#minimum-payment'],
  })
  static checkoutTotal(orderTotal: number, isVip = false): number {
    return Math.round(orderTotal * (1 - Pricing.discountRate(orderTotal, isVip)) * 100) / 100;
  }
}

console.log(Pricing.checkoutTotal(200, true), (Pricing.discountRate as any).intentContract.intent);
