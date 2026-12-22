<?php

/*
 * snapWONDERS Intent Lock — lock the intent of a function to its code
 *
 * Copyright (c) 2026 Golden Software Engineers Pty Ltd (snapWONDERS). MIT Licensed — see LICENSE.
 * Author: Kenneth Springer @ snapWONDERS <kenneth@snapwonders.com> (https://kennethbspringer.au)
 */

declare(strict_types=1);

/**
 * Intent contract attribute for PHP 8
 *
 * Passive metadata, read two ways:
 *   - statically by scan_php.php (nikic/php-parser, never includes or runs the file);
 *   - at runtime through Reflection: (new ReflectionMethod($c, $m))->getAttributes(IntentContract::class).
 *
 * `ensures` is the name of a static method on the same class taking (result, ...args) and
 * returning bool. PHP attribute arguments must be constant expressions, so a closure cannot
 * sit in the attribute itself (PHP 8.5 allows static closures in constant expressions; this
 * prototype targets 8.2). Approval lives in intent-lock.json, never in the source.
 */
#[Attribute(Attribute::TARGET_METHOD | Attribute::TARGET_FUNCTION)]
final class IntentContract
{
    /**
     * @param list<string> $invariants
     * @param list<string> $serves ids of the blueprint sections this function carries out
     */
    public function __construct(
        public readonly string $intent,
        public readonly array $invariants = [],
        public readonly ?string $ensures = null,
        public readonly array $serves = [],
    ) {}
}
