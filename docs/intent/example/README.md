# Example: linking contracts to a blueprint

`pricing.md` is a small blueprint: the business-level rules, written for people. Each rule sits between
`<!-- intent-id: ... -->` markers. Functions name the rules they carry out:

```python
@intent(
    intent='Discount rate for an order; never more than 30% in total, even for VIPs.',
    invariants=['Result is between 0.0 and 0.30.', ...],
    serves=['pricing#discount-cap'],
)
def discount_rate(order_total, is_vip=False): ...
```

```php
#[IntentContract(
    intent: 'Discount rate for an order; never more than 30% in total, even for VIPs.',
    invariants: [...],
    serves: ['pricing#discount-cap'],
)]
public static function rate(float $orderTotal, bool $isVip = false): float
```

```typescript
@intent({
  intent: 'Discount rate for an order; never more than 30% in total, even for VIPs.',
  invariants: [...],
  serves: ['pricing#discount-cap'],
})
static discountRate(orderTotal: number, isVip = false): number
```

When a person approves a function, the lock file also stores a fingerprint and the text of each section it serves.

## Down: a blueprint rule changes

Change the cap in `pricing.md` from 30% to 35% and run the report:

```
python python/intent_lock.py report --src examples docs/intent/example
```

```
BLUEPRINT_CHANGED examples/py/discount.py::discount_rate
VERIFIED      examples/py/discount.py::checkout_total
VERIFIED      examples/py/discount.py::Gst.component
BLUEPRINT_CHANGED examples/php/Discount.php::Discount::rate
BLUEPRINT_CHANGED examples/ts/pricing.ts::Pricing.discountRate
VERIFIED      examples/ts/pricing.ts::Pricing.checkoutTotal
-- 3 of 6 need review
```

Only the functions that serve `pricing#discount-cap` are flagged, in all three languages. `checkout_total` and
`Pricing.checkoutTotal` serve a different section and are left alone. The review list groups them under the one changed rule:

```markdown
## Blueprint section changed - `pricing#discount-cap`

**Was:** No order is discounted by more than 30% in total, including VIP orders.

**Now:** No order is discounted by more than 35% in total, including VIP orders.

Re-check these functions against the new rule:

- `examples/py/discount.py::discount_rate`
- `examples/php/Discount.php::Discount::rate`
- `examples/ts/pricing.ts::Pricing.discountRate`
```

Rewording the notes outside the markers, or re-wrapping a rule over two lines, flags nothing.

## Up: a contract is reworded

If someone rewords `discount_rate`'s intent to allow 35%, it is `INTENT_DRIFT` as usual, and the review list also
shows it under **Proposed blueprint changes**, beside the text of `pricing#discount-cap`. Either the rewording is
wrong, or the blueprint needs updating. The tool never edits the blueprint: its owner decides.

All of the above is checked by `demo/run_demo.py` and `tests/test_intent_lock.py`.
