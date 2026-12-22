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
  })
  static discountRate(orderTotal: number, isVip = false): number {
    if (orderTotal < 0) throw new RangeError('order total cannot be negative');
    let rate = orderTotal > 100 ? 0.10 : 0.0;
    if (isVip) rate += 0.05;
    return Math.min(rate, 0.30);
  }
}

console.log(Pricing.discountRate(150, true), (Pricing.discountRate as any).intentContract.intent);
