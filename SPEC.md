# intent-lock format, draft 0.1

Status: draft for discussion. Breaking changes are expected until 1.0.

## 1. Contract

A contract is attached to one function or method, in the language's own syntax (a Python decorator, a PHP 8 attribute, a TypeScript decorator, or a comment in a fixed format where a language has none).

| Field | Required | Meaning |
|---|---|---|
| `intent` | yes | What the function is for, in plain words. A string literal, so tools can read it without running code |
| `invariants` | no | Rules that must stay true, each a plain-words string literal |
| `serves` | no | Ids of the blueprint sections this function carries out (see §4a) |
| `ensures` | no | An executable postcondition. Python: a callable `(result, *args, **kwargs) -> bool`. PHP: the name of a static method on the same class |

## 2. Symbol

`<path relative to the folder holding the lock file>::<Class>.<method>` for Python and TypeScript, `<path>::<Class>::<method>` for PHP, `<path>::<function>` for free functions.

## 3. Fingerprints

**code_hash**: the first 16 hex characters of SHA-256 over a canonical dump of the function's syntax tree, with:

1. the contract decorator or attribute removed (only that one: every other decorator or attribute is part of the code),
2. the docstring removed (Python),
3. comments and source positions removed (in PHP, empty statements left by trailing comments are dropped),
4. literals as the language parses them (`0.30` and `0.3` are the same).

The canonical dump is language-specific: Python uses `ast.dump(..., include_attributes=False)`, PHP a JSON encoding of node types and sub-nodes, TypeScript a JSON encoding of syntax kinds with identifier and literal text from the compiler API. Fingerprints are compared only within a language. Because `ast.dump` output changes between Python versions, the lock file records the parser versions under `hasher`, and a checker must warn when they differ.

The fingerprint covers the function's own syntax tree only. A module constant it reads, configuration, and called functions without a contract are outside it.

**contract_hash**: the first 16 hex characters of SHA-256 over the UTF-8 bytes of `{"intent": <intent>, "invariants": [<invariants>]}`, encoded with `", "` and `": "` separators and no ASCII escaping (Python's default `json.dumps(..., ensure_ascii=False)`).

## 4. Lock file

`intent-lock.json`, committed with the code. See `schema/intent-lock.schema.json`.

```json
{
  "version": 1,
  "hasher": { "python": "3.11", "php-parser": "v5.10.0" },
  "approved": {
    "examples/py/discount.py::checkout_total": {
      "code_hash": "…",
      "contract_hash": "…",
      "intent": "Amount a customer pays for an order after discount.",
      "invariants": ["A customer always pays at least 70% of the order total."],
      "relies_on": { "examples/py/discount.py::discount_rate": "<its contract_hash at approval>" },
      "approved_by": "Kenneth Springer",
      "approved_at": "2026-12-20T10:00:00+00:00"
    }
  }
}
```

`approved_by` and `approved_at` record who approved and when. `relies_on` records the contract_hash of every function with a contract that this function calls, as it was when this function was approved. A caller relies on what its callees promise, not on how they do it.

Calls are resolved only where that needs no guessing: a free function called by name in the same file, `self.m()` / `cls.m()` / `$this->m()` / `self::m()` within the same class, and `Class.m()` / `Class::m()` by class name. Calls on other objects, callbacks and calls through variables are not followed.

## 4a. Blueprints

A blueprint is a Markdown document of business-level rules, owned by a person. Each rule a function can serve sits between markers:

```markdown
<!-- intent-id: pricing#discount-cap -->
No order is discounted by more than 30% in total, including VIP orders.
<!-- /intent-id -->
```

Ids are unique across all scanned documents. Only the text between the markers counts. **section_hash** is the first 16 hex characters of SHA-256 over that text with all runs of whitespace replaced by one space and the ends trimmed, so re-wrapping is not a change.

At approval, each lock entry stores `serves: {<id>: <section_hash>}`, and the lock's top-level `blueprints` map stores each served section's file, hash and text, so a review can show the old rule beside the new one. A function cannot be approved while it serves an id no document marks.

The tool never edits a blueprint. A contract with `serves` whose intent or rules change is reported as a *proposed blueprint change* for the blueprint's owner to accept (by editing the blueprint, which flags its other functions) or reject.

## 5. Statuses

| Status | Rule |
|---|---|
| `VERIFIED` | code_hash and contract_hash equal the approval, and every `relies_on` hash equals the callee's current contract_hash |
| `CODE_DRIFT` | code_hash differs, contract_hash equal |
| `INTENT_DRIFT` | contract_hash differs, code_hash equal |
| `BOTH_DRIFT` | both differ |
| `RELIES_ON_CHANGED` | own hashes equal, but a relied-on callee's contract_hash changed, or the set of contracted callees changed |
| `BLUEPRINT_CHANGED` | own hashes and relied-on promises unchanged, but a served section's hash changed, or the set of served sections changed |
| `UNAPPROVED` | no approval |
| `ORPHANED` | an approval with no matching symbol in the source |

A checker exits non-zero when any status is not `VERIFIED`.

## 6. Approval

Approval is a person's act. Tools may queue, explain and recommend, but an agent must not approve its own change. Implementations should tie approvals to the reviewer, for example a signed commit of the lock file.

## 7. Outputs

A checker should be able to write the review queue for people (Markdown) and for agents (JSON: intent, invariants, source, the previous approved intent when it changed, and the callee promises for `RELIES_ON_CHANGED`), and an `llms.txt`-style summary of all contracts. Blueprint drift is grouped per changed section (old text, new text, the functions serving it), not per function.

## Prior art

Requirements-traceability tools already link written requirements to code and tests, some with reviewed fingerprints and "suspect" links when either side changes: Doorstop, Sphinx-Needs and OpenFastTrace among them. Unison identifies code by a hash of its syntax tree. Design by Contract (Eiffel, Ada SPARK, Dafny, JML, icontract, deal) covers executable and proved contracts. intent-lock borrows from all of these and aims smaller: plain-language intent per function, in the language's own syntax, readable by people and agents, bound to a fingerprint and a person's approval.

## Open questions

- Should `ensures` be part of contract_hash?
- Following calls across languages and services.
- A comment format for languages without attributes (Go, C, plain JavaScript functions).
- Signing approvals.
