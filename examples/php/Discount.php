<?php

/*
 * snapWONDERS Intent Lock — lock the intent of a function to its code
 *
 * Copyright (c) 2026 Golden Software Engineers Pty Ltd (snapWONDERS). MIT Licensed — see LICENSE.
 * Author: Kenneth Springer @ snapWONDERS <kenneth@snapwonders.com> (https://kennethbspringer.au)
 */

declare(strict_types=1);

require_once __DIR__ . '/../../php/IntentContract.php';

/** Example: the discount function from the article. */
final class Discount
{
    #[IntentContract(
        intent: 'Discount rate for an order; never more than 30% in total, even for VIPs.',
        invariants: [
            'Result is between 0.0 and 0.30.',
            'A negative order total raises InvalidArgumentException.',
            'VIP adds 0.05 on top of the volume discount.',
        ],
        ensures: 'ensuresRate',
        serves: ['pricing#discount-cap'],
    )]
    public static function rate(float $orderTotal, bool $isVip = false): float
    {
        // Comments and formatting are not part of the code hash.
        if ($orderTotal < 0) {
            throw new InvalidArgumentException('order total cannot be negative');
        }
        $rate = $orderTotal > 100 ? 0.10 : 0.0;
        if ($isVip) {
            $rate += 0.05;
        }
        return min($rate, 0.30);
    }

    public static function ensuresRate(float $result, float $orderTotal, bool $isVip = false): bool
    {
        return $result >= 0.0 && $result <= 0.30;
    }
}
