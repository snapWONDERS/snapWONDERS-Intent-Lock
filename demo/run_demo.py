#
# snapWONDERS Intent Lock — lock the intent of a function to its code
#
# Copyright (c) 2026 Golden Software Engineers Pty Ltd (snapWONDERS). MIT Licensed — see LICENSE.
# Author: Kenneth Springer @ snapWONDERS <kenneth@snapwonders.com> (https://kennethbspringer.au)
#

"""Reproduces the results in the article on a temporary copy of the examples.

    python demo/run_demo.py

Needs Python 3.10+. For the PHP examples, PHP 8.2+ with `composer install` run in php/; for the TypeScript
examples, Node with `npm install` run in typescript/. Examples whose tools are missing are skipped.
Exits non-zero if any step gives a different result from the one expected.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(REPO, 'python', 'intent_lock.py')


def run(work: str, *args: str) -> dict[str, str]:
    out = subprocess.run([sys.executable, TOOL, *args, '--src', 'examples', 'docs/intent/example'], cwd=work,
                         capture_output=True, text=True, encoding='utf-8')
    if out.returncode not in (0, 1) or (out.returncode == 1 and '-- ' not in out.stdout):
        sys.exit(f'intent_lock.py {" ".join(args)} failed:\n{out.stdout}{out.stderr}')
    rows = {}
    for line in out.stdout.splitlines():
        parts = line.split()
        if len(parts) == 2 and '::' in parts[1]:
            rows[parts[1].split('/')[-1]] = parts[0]
    return rows


def edit(path: str, old: str, new: str) -> None:
    with open(path, encoding='utf-8') as f:
        text = f.read()
    assert old in text, f'anchor not found in {path}: {old!r}'
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text.replace(old, new, 1))


def expect(step: str, got: dict[str, str], want: dict[str, str]) -> bool:
    ok = all(got.get(k) == v for k, v in want.items())
    print(f'{"PASS" if ok else "FAIL"}  {step}')
    for k, v in want.items():
        print(f'      {got.get(k, "missing"):<18} {k}' + ('' if got.get(k) == v else f'   (expected {v})'))
    return ok


def main() -> int:
    php = shutil.which('php') is not None and os.path.exists(os.path.join(REPO, 'php', 'vendor', 'autoload.php'))
    tsc = shutil.which('node') is not None and os.path.exists(os.path.join(REPO, 'typescript', 'node_modules', 'typescript'))
    with tempfile.TemporaryDirectory() as tmp:
        work = os.path.join(tmp, 'repo')
        shutil.copytree(REPO, work, ignore=shutil.ignore_patterns('.git', 'intent-out', '__pycache__'))
        if not php:
            shutil.rmtree(os.path.join(work, 'examples', 'php'))
            print('(PHP or php/vendor not found: skipping the PHP examples)')
        if not tsc:
            shutil.rmtree(os.path.join(work, 'examples', 'ts'))
            print('(Node or typescript/node_modules not found: skipping the TypeScript examples)')
        py = os.path.join(work, 'examples', 'py', 'discount.py')
        pp = os.path.join(work, 'examples', 'php', 'Discount.php')
        base_py = open(py, encoding='utf-8').read()
        base_pp = open(pp, encoding='utf-8').read() if php else ''
        tp = os.path.join(work, 'examples', 'ts', 'pricing.ts')
        base_tp = open(tp, encoding='utf-8').read() if tsc else ''
        D, C, G, P = 'discount.py::discount_rate', 'discount.py::checkout_total', 'discount.py::Gst.component', 'Discount.php::Discount::rate'
        T, TC = 'pricing.ts::Pricing.discountRate', 'pricing.ts::Pricing.checkoutTotal'
        TS = (lambda d, c: {T: d, TC: c} if tsc else {})
        allv = {D: 'VERIFIED', C: 'VERIFIED', G: 'VERIFIED', **({P: 'VERIFIED'} if php else {}), **TS('VERIFIED', 'VERIFIED')}

        def restore() -> None:
            open(py, 'w', encoding='utf-8', newline='\n').write(base_py)
            if php:
                open(pp, 'w', encoding='utf-8', newline='\n').write(base_pp)
            if tsc:
                open(tp, 'w', encoding='utf-8', newline='\n').write(base_tp)
        results = []

        results.append(expect('new contracts are unapproved', run(work, 'report'), {D: 'UNAPPROVED', C: 'UNAPPROVED'}))
        run(work, 'approve', '--all')
        results.append(expect('after approval everything is verified', run(work, 'report'), allv))

        edit(py, '    rate = 0.10 if order_total > 100 else 0.0', '    # volume tier\n\n    rate = (0.10 if order_total > 100\n            else 0.0)')
        edit(py, '    return min(rate, 0.30)', '    return min(rate, 0.3)  # 0.30 written as 0.3\n    # trailing comment')
        if php:
            edit(pp, '$rate = $orderTotal > 100 ? 0.10 : 0.0;', '$rate   =   $orderTotal > 100\n            ? 0.10   // tier\n            : 0.0;')
            edit(pp, '        return min($rate, 0.30);\n    }', '        return min($rate, 0.30);\n        // trailing comment\n    }')
        if tsc:
            edit(tp, '    return Math.min(rate, 0.30);', '    // the cap\n    return Math.min(rate,\n                    0.3);')
        results.append(expect('comments, spacing and 0.30 vs 0.3 change nothing', run(work, 'report'), allv))

        restore()
        edit(py, '    return min(rate, 0.30)', '    return min(rate, 0.35)')
        if tsc:
            edit(tp, '    return Math.min(rate, 0.30);', '    return Math.min(rate, 0.35);')
        if php:
            edit(pp, "'VIP adds 0.05 on top of the volume discount.',", "'VIP adds 0.10 on top of the volume discount.',")
        results.append(expect('cap 0.30 -> 0.35 is code drift; a reworded rule is intent drift', run(work, 'report'),
                              {D: 'CODE_DRIFT', C: 'VERIFIED', G: 'VERIFIED', **({P: 'INTENT_DRIFT'} if php else {}),
                               **TS('CODE_DRIFT', 'VERIFIED')}))

        restore()
        edit(py, "never more than 30% in total, even for VIPs.'", "never more than 35% in total, even for VIPs.'")
        if tsc:
            edit(tp, "never more than 30% in total, even for VIPs.'", "never more than 35% in total, even for VIPs.'")
        results.append(expect("a changed promise flags the caller that relies on it", run(work, 'report'),
                              {D: 'INTENT_DRIFT', C: 'RELIES_ON_CHANGED', G: 'VERIFIED', **TS('INTENT_DRIFT', 'RELIES_ON_CHANGED')}))
        review = open(os.path.join(work, 'intent-out', 'intent-review.md'), encoding='utf-8').read()
        ok = '## Proposed blueprint changes' in review and 'pricing#discount-cap' in review
        print(f'{"PASS" if ok else "FAIL"}  ...and the reworded contract is listed as a proposed change to blueprint section pricing#discount-cap')
        results.append(ok)

        restore()
        bp = os.path.join(work, 'docs', 'intent', 'example', 'pricing.md')
        edit(bp, 'Background: the cap was set', 'Background, reworded:   the cap was set')
        edit(bp, 'No order is discounted by more than 30% in total, including VIP orders.',
             'No order is discounted by more than 30% in total,\nincluding VIP orders.')
        results.append(expect('rewording notes outside a section, or re-wrapping it, changes nothing', run(work, 'report'), allv))
        edit(bp, 'more than 30% in total', 'more than 35% in total')
        results.append(expect('a changed blueprint section flags only the functions that serve it', run(work, 'report'),
                              {D: 'BLUEPRINT_CHANGED', C: 'VERIFIED', G: 'VERIFIED', **({P: 'BLUEPRINT_CHANGED'} if php else {}),
                               **TS('BLUEPRINT_CHANGED', 'VERIFIED')}))
    print('\nAll steps passed.' if all(results) else '\nSome steps failed.')
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main())
