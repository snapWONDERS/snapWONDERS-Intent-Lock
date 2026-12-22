#
# snapWONDERS Intent Lock — lock the intent of a function to its code
#
# Copyright (c) 2026 Golden Software Engineers Pty Ltd (snapWONDERS). MIT Licensed — see LICENSE.
# Author: Kenneth Springer @ snapWONDERS <kenneth@snapwonders.com> (https://kennethbspringer.au)
#

"""Intent contracts for Python

A contract binds four things to one function:
  intent       - what the function is for, in plain words (humans and agents read the same text)
  invariants   - rules that must stay true, in plain words
  ensures      - optional executable postcondition: ensures(result, *args, **kwargs) -> bool
  (approval)   - a reviewer's sign-off on the PAIR (code hash, contract hash), kept in
                 intent-lock.json, never in the source, so approving does not edit the code

Two ways to read contracts:
  * statically (this module's scan()) - parses source with the stdlib ast module and never
    imports or runs the code. This is what CI and agents use.
  * at runtime - the decorator only attaches metadata (passive, like a PHP attribute) and,
    when ensures= is given, checks the postcondition on each call.

Hashes:
  code_hash      sha256 of the function's AST with decorators and docstring removed;
                 ast.dump() leaves out line/column numbers, so formatting and comments
                 do not count as a change.
  contract_hash  sha256 of the intent + invariants text. Changing what the function is
                 FOR is drift too, even when the code did not move.

Stdlib only - no new dependency.
"""
from __future__ import annotations

import ast
import functools
import hashlib
import json
import os
import re
from typing import Any, Callable, cast

# Every name the scanner accepts as the decorator (bare or dotted, e.g. ic.intent).
DECORATOR_NAMES = {'intent'}


class ContractViolation(AssertionError):
    pass


def intent(intent: str, invariants: list[str] | None = None,
           ensures: Callable[..., bool] | None = None,
           serves: list[str] | None = None) -> Callable:
    """Attach an intent contract. Passive unless ensures= is given.

    serves: ids of the blueprint sections this function carries out, e.g. ['pricing#discount-cap'].
    A section is a block in a Markdown document between <!-- intent-id: ID --> and <!-- /intent-id -->."""
    def decorate(fn: Callable) -> Callable:
        meta = {'intent': intent, 'invariants': list(invariants or []), 'serves': list(serves or [])}
        if ensures is None:
            setattr(fn, '__intent_contract__', meta)
            return fn
        check = ensures

        @functools.wraps(fn)
        def checked(*args: Any, **kwargs: Any) -> Any:
            result = fn(*args, **kwargs)
            if not check(result, *args, **kwargs):
                raise ContractViolation(f'{fn.__qualname__}: postcondition failed for '
                                        f'result {result!r}. Intent: {intent}')
            return result
        setattr(checked, '__intent_contract__', meta)
        return checked
    return decorate


# ---------------------------------------------------------------- static side

def _sha(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]


def contract_hash(intent_text: str, invariants: list[str]) -> str:
    return _sha(json.dumps({'intent': intent_text, 'invariants': invariants}, ensure_ascii=False))


def _decorator_name(node: ast.expr) -> str | None:
    target = node.func if isinstance(node, ast.Call) else node
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        return target.attr
    return None


def _call_hints(fn: ast.AST, cls: str) -> set[str]:
    """Calls that can be resolved without running code: f(), self.m(), cls.m(), Class.m().
    Anything else (obj.get(), callbacks, calls through variables) is not followed."""
    hints: set[str] = set()
    for c in ast.walk(fn):
        if not isinstance(c, ast.Call):
            continue
        f = c.func
        if isinstance(f, ast.Name):
            hints.add(f.id)
        elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
            owner = cls if f.value.id in ('self', 'cls') and cls else f.value.id
            if owner and owner[0].isupper():
                hints.add(f'{owner}.{f.attr}')
    return hints


def code_hash(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    clone = cast(ast.FunctionDef, ast.parse(ast.unparse(fn)).body[0])   # deep copy, positions irrelevant
    # Only the contract itself is not code. Every other decorator (@login_required, @cache...) is.
    clone.decorator_list = [d for d in clone.decorator_list if _decorator_name(d) not in DECORATOR_NAMES]
    body = clone.body
    first = body[0] if body else None
    if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
        clone.body = body[1:] or [ast.Pass()]
    return _sha(ast.dump(clone, annotate_fields=True, include_attributes=False))


def _literal(node: ast.expr | None) -> Any:
    if node is None:
        return None
    try:
        return ast.literal_eval(node)
    except ValueError:
        return None


def scan_file(path: str, root: str) -> list[dict]:
    with open(path, encoding='utf-8') as f:
        tree = ast.parse(f.read(), filename=path)
    module = os.path.relpath(path, root).replace(os.sep, '/')
    found: list[dict] = []

    def walk(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                walk(child, f'{prefix}{child.name}.')
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for dec in child.decorator_list:
                    if _decorator_name(dec) in DECORATOR_NAMES and isinstance(dec, ast.Call):
                        kw = {k.arg: k.value for k in dec.keywords}
                        text = _literal(kw.get('intent') or (dec.args[0] if dec.args else None))
                        inv = _literal(kw.get('invariants') or (dec.args[1] if len(dec.args) > 1 else None)) or []
                        serves = _literal(kw.get('serves')) or []
                        if not isinstance(serves, list) or not all(isinstance(s, str) for s in serves):
                            raise ValueError(f'{module}:{child.lineno}: serves must be a list of string literals')
                        if not isinstance(text, str):
                            raise ValueError(f'{module}:{child.lineno}: intent must be a string literal '
                                             '(the scanner never runs code to find it)')
                        calls = sorted(_call_hints(child, prefix.rstrip('.')))
                        found.append({
                            'calls': calls,
                            'symbol': f'{module}::{prefix}{child.name}',
                            'lang': 'python',
                            'file': module,
                            'line': child.lineno,
                            'intent': text,
                            'invariants': inv,
                            'has_ensures': 'ensures' in kw,
                            'serves': sorted(serves),
                            'code_hash': code_hash(child),
                            'contract_hash': contract_hash(text, inv),
                        })
                walk(child, f'{prefix}{child.name}.')

    walk(tree, '')
    return found


def scan(paths: list[str], root: str) -> list[dict]:
    out: list[dict] = []
    for p in paths:
        if os.path.isdir(p):
            for d, dirs, files in os.walk(p):
                dirs[:] = [x for x in dirs if x not in ('vendor', 'node_modules', '.git')]
                out += [e for f in sorted(files) if f.endswith('.py') for e in scan_file(os.path.join(d, f), root)]
        elif p.endswith('.py'):
            out += scan_file(p, root)
    return out


if __name__ == '__main__':
    import sys
    print(json.dumps(scan(sys.argv[1:] or ['.'], os.getcwd()), indent=2, ensure_ascii=False))


# ------------------------------------------------------------- blueprints

BLUEPRINT_OPEN = re.compile(r'<!--\s*intent-id:\s*([A-Za-z0-9_.#/-]+)\s*-->')
BLUEPRINT_CLOSE = re.compile(r'<!--\s*/intent-id\s*-->')
CODE_SPANS = re.compile(r'^(`{3,}|~{3,})[^\n]*\n.*?^\1[^\n]*$|`[^`\n]+`', re.S | re.M)


def section_hash(text: str) -> str:
    """Whitespace-normalised, so re-wrapping a paragraph is not a change."""
    return _sha(' '.join(text.split()))


def scan_blueprints(paths: list[str], root: str) -> dict[str, dict]:
    """Every marked section in the Markdown files under paths: id -> {file, line, text, hash}.
    Only the text between the markers counts; commentary around them can change freely."""
    files: list[str] = []
    for p in paths:
        if os.path.isdir(p):
            for d, dirs, fs in os.walk(p):
                dirs[:] = [x for x in dirs if x not in ('vendor', 'node_modules', '.git')]
                files += [os.path.join(d, f) for f in sorted(fs) if f.endswith('.md')]
        elif p.endswith('.md'):
            files.append(p)
    out: dict[str, dict] = {}
    for path in files:
        rel = os.path.relpath(path, root).replace(os.sep, '/')
        with open(path, encoding='utf-8') as f:
            text = f.read()
        # Markers quoted in code (fenced blocks or `inline` spans) are examples, not sections:
        # blank them out, keeping positions, before searching.
        masked = CODE_SPANS.sub(lambda c: re.sub(r'[^\n]', ' ', c.group(0)), text)
        pos = 0
        while (m := BLUEPRINT_OPEN.search(masked, pos)):
            end = BLUEPRINT_CLOSE.search(masked, m.end())
            if not end:
                raise ValueError(f'{rel}: section {m.group(1)} has no closing <!-- /intent-id -->')
            sid = m.group(1)
            if sid in out:
                raise ValueError(f'{rel}: section id {sid} is also used in {out[sid]["file"]}')
            body = text[m.end():end.start()].strip()
            out[sid] = {'file': rel, 'line': text.count('\n', 0, m.start()) + 1, 'text': body, 'hash': section_hash(body)}
            pos = end.end()
    return out
