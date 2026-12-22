# snapWONDERS Intent Lock

Lock the intent of a function to its code, so people and AI agents only re-check what changed.

Each function carries **what it is for** and **the rules it must keep**, as a decorator (Python), an attribute (PHP 8) or a decorator (TypeScript). A checker takes a **fingerprint** of the function's code from the parsed syntax tree, so comments and formatting don't count. A person approves the pairing of code and intent, and the approval goes into a lock file next to the code. A function can also name the business rule it carries out in a blueprint document. In the build, the checker lists only the functions whose code, intent, relied-on promises or blueprint rules have moved since that approval.

This is a research prototype and a draft spec, not a finished tool. It was written to go with the article [*Hybrid Code Contracts for Humans and AI: Intent Is the New Code, Part Two*](https://kennethbspringer.au/2026/12/22/hybrid-code-contracts-for-humans-and-ai-intent-is-the-new-code-part-two/) by Kenneth Springer, which walks through every result below. Feedback and pull requests are welcome.

![The pipeline: write the intent, change the code, the build runs the checker, only what moved goes to review, a person approves](docs/images/pipeline.png)

## Try it

```
python demo/run_demo.py
python -m unittest discover -s tests
```

The demo copies the examples to a temporary folder and reproduces the results in the article:

- New contracts are `UNAPPROVED`. After approval they are `VERIFIED`.
- Comments, spacing, line breaks and `0.30` written as `0.3` change nothing.
- Changing a discount cap from `0.30` to `0.35` is `CODE_DRIFT`, even though every test still passes.
- Rewording a rule is `INTENT_DRIFT`.
- When a function's promise changes, every function that calls it and relies on it is flagged `RELIES_ON_CHANGED`. A change to its code alone leaves its callers alone:

  ![Two cases: when a called function only changes its code, its callers are not re-checked; when its promise changes, its callers are flagged](docs/images/calls.png)

- When a rule in a blueprint document changes, only the functions that serve that rule are flagged `BLUEPRINT_CHANGED`. A reworded contract that serves a rule is listed as a proposed blueprint change. See [`docs/intent/example`](docs/intent/example/README.md).

Python 3.10+ runs the Python examples. For the PHP examples, install PHP 8.2+ and run `composer install` in `php/`. For the TypeScript examples, install Node and run `npm install` in `typescript/`. Examples whose tools are missing are skipped.

## Use it on your own code

```python
from intent_contracts import intent

@intent(
    intent='Discount rate for an order; never more than 30% in total, even for VIPs.',
    invariants=['Result is between 0.0 and 0.30.'],
    ensures=lambda r, *a, **k: 0.0 <= r <= 0.30,   # optional runtime check
    serves=['pricing#discount-cap'],               # optional: the blueprint rule it carries out
)
def discount_rate(order_total: float, is_vip: bool = False) -> float:
    ...
```

```php
#[IntentContract(
    intent: 'Discount rate for an order; never more than 30% in total, even for VIPs.',
    invariants: ['Result is between 0.0 and 0.30.'],
)]
public static function rate(float $orderTotal, bool $isVip = false): float
```

```
python python/intent_lock.py report --src src             # exit code 1 if anything needs review
python python/intent_lock.py approve <symbol> --src src   # a person signs off
```

`approve` records who approved (`--by`, default `git config user.name`) and when. `report` writes three files to `intent-out/`: a review list for people (`intent-review.md`), the same list for an agent (`intent-lock.report.json`), and an `llms-intent.txt` summary of every contract.

## What is in here

| Path | What it is |
|---|---|
| `SPEC.md` | The draft format: contract fields, fingerprints, lock file, statuses, the approval rule |
| `schema/intent-lock.schema.json` | JSON Schema for the lock file |
| `python/` | The decorator, the static scanner (stdlib `ast`, never runs your code), and the `report` / `approve` tool |
| `php/` | The `#[IntentContract]` attribute and a static scanner built on nikic/php-parser |
| `typescript/` | The `@intent` decorator (TC39 standard decorators, class methods) and a static scanner built on the TypeScript compiler API |
| `examples/` | The discount example from the article in Python, PHP and TypeScript |
| `docs/intent/example/` | An example blueprint (business rules in Markdown) that the examples serve, with real output |
| `demo/` | The script that reproduces the article's results |
| `tests/` | Tests for the checker, including the edge cases found in review |

## What it doesn't do yet

- The fingerprint covers the function's own code. A module constant it reads, configuration, and called functions without a contract are outside it, so put contracts on the functions that hold the rules.
- Calls are followed only where that needs no guessing (same-file functions, the same class, or a named class), within one language. Calls on other objects, through a variable, a callback or another service are not seen.
- Lock files are only comparable between the same Python and php-parser versions. The lock records them and the checker warns when they differ.
- Nothing stops an agent with shell access from running `approve`. Tie approvals to a reviewer, for example a signed commit of the lock file.
- Nothing checks that the intent text is true. That is still the review. The tool makes sure the review happens, and only where something moved.
- A change to a runtime check (`ensures`) is not counted as drift yet.
- Blueprint links are per marked section. Contracts that serve no section, and sections no contract serves, are not reported yet.
- C++ and Go are described in the article, not implemented here. There is no MCP server yet.

## Related work

Requirements-traceability tools such as Doorstop, Sphinx-Needs and OpenFastTrace already link requirements to code, some with reviewed fingerprints and suspect links. Unison identifies code by a hash of its syntax tree. Design by Contract (Eiffel), Ada SPARK, Dafny, JML, and the Python libraries icontract and deal cover executable contracts, and in some cases proofs. Spec-driven tools such as GitHub Spec Kit and OpenSpec keep a spec beside the code. W3C RDF, OWL and SHACL describe the business level. intent-lock sits between them: plain-language intent per function, bound to a fingerprint and a human approval.

## Licence

MIT. Copyright (c) 2026 Golden Software Engineers Pty Ltd (snapWONDERS). Author: Kenneth Springer @ snapWONDERS (https://kennethbspringer.au).
