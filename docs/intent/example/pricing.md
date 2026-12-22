# Pricing rules (example blueprint)

This is the business-level intent document (the blueprint) that the functions in `examples/` carry out. Each function names the section it serves with `serves=[...]` (Python), `serves: [...]` (PHP attribute) or `serves: [...]` in the `@intent({...})` object (TypeScript). Only the text between the
`intent-id` markers is fingerprinted, so notes like this one can change freely.

## Discounts

<!-- intent-id: pricing#discount-cap -->
No order is discounted by more than 30% in total, including VIP orders.
<!-- /intent-id -->

Background: the cap was set when the VIP tier was introduced.

## What a customer pays

<!-- intent-id: pricing#minimum-payment -->
A customer always pays at least 70% of the order total.
<!-- /intent-id -->
