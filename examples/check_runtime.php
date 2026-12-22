<?php

/*
 * snapWONDERS Intent Lock — lock the intent of a function to its code
 *
 * Copyright (c) 2026 Golden Software Engineers Pty Ltd (snapWONDERS). MIT Licensed — see LICENSE.
 * Author: Kenneth Springer @ snapWONDERS <kenneth@snapwonders.com> (https://kennethbspringer.au)
 */

declare(strict_types=1);

/**
 * Runtime side of the PHP prototype: reads #[IntentContract] through Reflection, calls the
 * method and checks its `ensures` method. A wrapper like this is what a framework would put
 * in a decorator/proxy; plain PHP has no call-time hook, so it is explicit here.
 */
require_once __DIR__ . '/php/Discount.php';

function ic_call(string $class, string $method, mixed ...$args): mixed
{
    $ref = new ReflectionMethod($class, $method);
    $result = $ref->invoke(null, ...$args);
    foreach ($ref->getAttributes(IntentContract::class) as $a) {
        $c = $a->newInstance();
        if ($c->ensures !== null && !$class::{$c->ensures}($result, ...$args)) {
            throw new LogicException("$class::$method postcondition failed. Intent: {$c->intent}");
        }
    }
    return $result;
}

foreach ([[50.0, false], [150.0, false], [150.0, true]] as [$t, $v]) {
    printf("rate(%.0f, %s) = %.2f\n", $t, $v ? 'vip' : 'normal', ic_call(Discount::class, 'rate', $t, $v));
}
$c = (new ReflectionMethod(Discount::class, 'rate'))->getAttributes(IntentContract::class)[0]->newInstance();
echo 'intent (via Reflection): ', $c->intent, "\n";
