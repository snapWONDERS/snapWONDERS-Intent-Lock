#
# snapWONDERS Intent Lock — lock the intent of a function to its code
#
# Copyright (c) 2026 Golden Software Engineers Pty Ltd (snapWONDERS). MIT Licensed — see LICENSE.
# Author: Kenneth Springer @ snapWONDERS <kenneth@snapwonders.com> (https://kennethbspringer.au)
#

"""Intent lock file + drift report

  python python/intent_lock.py report  [--src DIR...] [--lock FILE] [--out-dir DIR]
  python python/intent_lock.py approve SYMBOL... [--src DIR...] [--lock FILE]
  python python/intent_lock.py approve --all     [--src DIR...] [--lock FILE]

Scans Python, PHP and TypeScript files under --src (paths relative to the current folder), compares each contract's
(code_hash, contract_hash) pair with the approved pair in the lock file and sorts it:

  VERIFIED        both hashes match the approval - nobody needs to look again
  CODE_DRIFT      the code changed, the intent did not - re-check code against intent
  INTENT_DRIFT    the intent/invariants changed, the code did not - re-check the code still fits
  BOTH_DRIFT      both changed
  RELIES_ON_CHANGED  own code and intent unchanged, but a contracted function it calls now
                  promises something different - re-check this intent against the new promise
  BLUEPRINT_CHANGED  own code and intent unchanged, but a blueprint section it serves
                  (serves=[...]) was reworded - re-check this intent against the new rule
  UNAPPROVED      never approved
  ORPHANED        approved once, no longer in the source (deleted or renamed)

Writes three files to --out-dir: intent-lock.report.json (the agent's work queue: only
the entries that need a look, with intent, invariants and the function source),
intent-review.md (the same queue for a human) and llms-intent.txt (every contract, as
context for any agent). "approve" is meant to be a person's act: it copies the current hashes
into the lock file with who approved and when. Nothing here stops an agent with shell access
from running it; tie approvals to a reviewer (e.g. a signed commit of the lock file).
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PHP_SCANNER = os.path.join(os.path.dirname(HERE), 'php', 'scan_php.php')
TS_SCANNER = os.path.join(os.path.dirname(HERE), 'typescript', 'scan_ts.cjs')
sys.path.insert(0, HERE)
import intent_contracts as ic  # noqa: E402

ROOT = os.getcwd()          # set to the lock file's folder in __main__; symbols are relative to it
SOURCES: list[str] = ['.']
BLUEPRINTS: dict[str, dict] = {}


def hasher() -> dict:
    """The parser versions the fingerprints depend on. ast.dump() output changes between Python
    versions, so a lock written by one version is only comparable with the same version."""
    out = {'python': f'{sys.version_info.major}.{sys.version_info.minor}'}
    lock = os.path.join(os.path.dirname(PHP_SCANNER), 'composer.lock')
    if os.path.exists(lock):
        with open(lock, encoding='utf-8') as f:
            for p in json.load(f).get('packages', []):
                if p['name'] == 'nikic/php-parser':
                    out['php-parser'] = p['version']
    return out


def _has(paths: list[str], ext: str) -> bool:
    for p in paths:
        if os.path.isfile(p):
            if p.endswith(ext):
                return True
            continue
        for _, dirs, files in os.walk(p):
            dirs[:] = [d for d in dirs if d not in ('vendor', 'node_modules', '.git')]
            if any(f.endswith(ext) for f in files):
                return True
    return False


def _has_php(paths: list[str]) -> bool:
    return _has(paths, '.php')


def _scan_ts() -> list[dict]:
    """TypeScript needs Node and the TypeScript compiler (npm install in typescript/). Without them the
    .ts files are skipped with a warning, so a Python- or PHP-only project needs neither."""
    if not _has(SOURCES, '.ts'):
        return []
    try:
        out = subprocess.run(['node', TS_SCANNER, *SOURCES], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    except OSError:
        print('WARNING: .ts files found but Node is not installed; TypeScript contracts skipped', file=sys.stderr)
        return []
    if out.returncode == 2:
        print(f'WARNING: {out.stderr.strip()}; TypeScript contracts skipped', file=sys.stderr)
        return []
    if out.returncode != 0:
        sys.exit(f'TypeScript scanner failed: {(out.stderr or out.stdout).strip()}')
    return json.loads(out.stdout)


def collect() -> list[dict]:
    BLUEPRINTS.clear()
    BLUEPRINTS.update(ic.scan_blueprints(SOURCES, ROOT))
    entries = ic.scan(SOURCES, ROOT)
    if _has_php(SOURCES):
        php = subprocess.run(['php', PHP_SCANNER, *SOURCES],
                             cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
        if php.returncode != 0:
            sys.exit(f'PHP scanner failed: {(php.stderr or php.stdout).strip()}')
        entries += json.loads(php.stdout)
    entries += _scan_ts()
    # Resolve each call hint to the contracted functions it names, within one language and one file
    # for free functions, or by class name for methods ("Class.method").
    index: dict[tuple[str, str], list[str]] = {}
    for e in entries:
        file_part, _, name_part = e['symbol'].partition('::')
        local = name_part.replace('::', '.')
        index.setdefault((e['lang'], local), []).append(e['symbol'])                 # Class.method or func
        if '.' not in local:
            index.setdefault((e['lang'], file_part + '::' + local), []).append(e['symbol'])
    for e in entries:
        file_part = e['symbol'].partition('::')[0]
        found: set[str] = set()
        for h in e.get('calls', []):
            if '.' in h:
                found.update(index.get((e['lang'], h), []))
            else:
                found.update(index.get((e['lang'], file_part + '::' + h), []))
        e['relies_on'] = sorted(found - {e['symbol']})
    return entries


def source_of(e: dict) -> str:
    with open(os.path.join(ROOT, e['file']), encoding='utf-8') as f:
        lines = f.read().splitlines()
    start = e['line'] - 1
    out = [lines[start]]
    indent = len(lines[start]) - len(lines[start].lstrip())
    for ln in lines[start + 1:]:
        depth = len(ln) - len(ln.lstrip())
        if e['lang'] in ('php', 'typescript'):    # attribute, signature, body: stop at the closing brace
            out.append(ln)
            if ln.strip() == '}' and depth == indent:
                break
            continue
        if ln.strip() and depth <= indent and not ln.lstrip().startswith(')'):
            break
        out.append(ln)
    return '\n'.join(out).rstrip()


def classify(e: dict, approved: dict | None, current: dict[str, dict]) -> str:
    if approved is None:
        return 'UNAPPROVED'
    code = approved['code_hash'] != e['code_hash']
    intent = approved['contract_hash'] != e['contract_hash']
    status = {(False, False): 'VERIFIED', (True, False): 'CODE_DRIFT',
              (False, True): 'INTENT_DRIFT', (True, True): 'BOTH_DRIFT'}[(code, intent)]
    if status == 'VERIFIED':
        # The caller was approved against its callees' PROMISES (intent + rules), not their code.
        # A callee whose code changed but whose promise did not leaves the caller alone; a callee
        # whose promise changed means the caller's own intent must be re-checked against it.
        relied = approved.get('relies_on', {})
        if set(relied) != set(e['relies_on']) or any(
                current.get(s, {}).get('contract_hash') != h for s, h in relied.items()):
            return 'RELIES_ON_CHANGED'
        # Same rule one level up: a function is approved against the TEXT of the blueprint
        # sections it serves. A reworded section flags exactly the functions that serve it.
        served = approved.get('serves', {})
        if set(served) != set(e.get('serves', [])) or any(
                BLUEPRINTS.get(s, {}).get('hash') != h for s, h in served.items()):
            return 'BLUEPRINT_CHANGED'
    return status


def load(lock: str) -> dict:
    if not os.path.exists(lock):
        return {'version': 1, 'approved': {}}
    with open(lock, encoding='utf-8') as f:
        return json.load(f)


def save(lock: str, data: dict) -> None:
    with open(lock, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, indent=2, ensure_ascii=False, sort_keys=True)
        f.write('\n')


def report(lock: str, out_dir: str) -> int:
    entries = collect()
    data = load(lock)
    approved = data['approved']
    if data.get('hasher') and data['hasher'] != hasher():
        print(f'WARNING: lock written with {data["hasher"]}, this run uses {hasher()}. '
              'Fingerprints may differ for that reason alone; re-approve with matching versions.', file=sys.stderr)
    current = {e['symbol']: e for e in entries}
    queue, rows, seen = [], [], set()
    for e in entries:
        seen.add(e['symbol'])
        status = classify(e, approved.get(e['symbol']), current)
        rows.append((status, e))
        if status != 'VERIFIED':
            item = {**e, 'status': status, 'approved': approved.get(e['symbol']), 'source': source_of(e)}
            if status == 'RELIES_ON_CHANGED':
                item['callee_intents'] = {s: {'intent': current[s]['intent'], 'invariants': current[s]['invariants'],
                                              'was': approved.get(s, {}).get('intent')} for s in e['relies_on'] if s in current}
            queue.append(item)
    # Group blueprint drift by section: one review item per changed section, with its functions.
    lock_bp = data.get('blueprints', {})
    sections: dict[str, dict] = {}
    for status, e in rows:
        for s in e.get('serves', []):
            was = approved.get(e['symbol'], {}).get('serves', {}).get(s)
            if status == 'BLUEPRINT_CHANGED' and BLUEPRINTS.get(s, {}).get('hash') != was:
                sec = sections.setdefault(s, {'id': s, 'was': lock_bp.get(s, {}).get('text'),
                                              'now': BLUEPRINTS.get(s, {}).get('text'), 'functions': []})
                sec['functions'].append(e['symbol'])
    # Upward: a reworded contract that serves a section may mean the blueprint needs updating.
    # Never applied automatically; listed for the blueprint's owner to accept or reject.
    proposals = [{'symbol': e['symbol'], 'section': s, 'section_text': BLUEPRINTS.get(s, {}).get('text'),
                  'intent_was': approved.get(e['symbol'], {}).get('intent'), 'intent_now': e['intent'],
                  'invariants_now': e['invariants']}
                 for status, e in rows if status in ('INTENT_DRIFT', 'BOTH_DRIFT') for s in e.get('serves', [])]
    missing = sorted({s for _, e in rows for s in e.get('serves', []) if s not in BLUEPRINTS})
    for sym, a in approved.items():
        if sym not in seen:
            rows.append(('ORPHANED', {'symbol': sym, 'intent': a.get('intent', '')}))
            queue.append({'symbol': sym, 'status': 'ORPHANED', 'approved': a})

    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, 'intent-lock.report.json'), 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'total': len(rows), 'needs_review': len(queue), 'queue': queue,
                   'blueprint_changes': list(sections.values()), 'proposed_blueprint_changes': proposals,
                   'missing_sections': missing}, f, indent=2, ensure_ascii=False)

    md = ['# Intent review queue', '',
          f'{len(rows)} contracts, {len(queue)} need a look, '
          f'{len(rows) - len(queue)} verified and skipped.', '']
    for s in missing:
        md += [f'**Missing blueprint section:** `{s}` is named in serves=[...] but no document marks it.', '']
    for sec in sections.values():
        md += [f'## Blueprint section changed - `{sec["id"]}`', '',
               f'**Was:** {sec["was"] or "(not recorded)"}', '', f'**Now:** {sec["now"] or "(section removed)"}', '',
               'Re-check these functions against the new rule:', '']
        md += [f'- `{f}`' for f in sec['functions']] + ['']
    if proposals:
        md += ['## Proposed blueprint changes', '',
               'These contracts were reworded and serve a blueprint section. Either the rewording is wrong, '
               'or the blueprint needs updating. The blueprint owner decides; nothing is changed automatically.', '']
        for p in proposals:
            md += [f'### `{p["section"]}` via `{p["symbol"]}`', '', f'**Section says:** {p["section_text"]}', '',
                   f'**Intent was:** {p["intent_was"]}', '', f'**Intent is now:** {p["intent_now"]}', '']
    for q in queue:
        if q['status'] == 'BLUEPRINT_CHANGED':
            continue                       # listed under its section above
        md += [f'## {q["status"]} - `{q["symbol"]}`', '']
        if q.get('intent'):
            md += [f'**Intent:** {q["intent"]}', '']
        for inv in q.get('invariants', []):
            md.append(f'- {inv}')
        for s, ci in q.get('callee_intents', {}).items():
            md += ['', f'**Relies on `{s}`, whose promise is now:** {ci["intent"]}']
            md += [f'- {inv}' for inv in ci['invariants']]
        if q.get('approved') and q['status'] == 'INTENT_DRIFT':
            md += ['', f'**Approved intent was:** {q["approved"].get("intent", "")}']
        if q.get('source'):
            md += ['', '```' + q['lang'], q['source'], '```']
        md.append('')
    with open(os.path.join(out_dir, 'intent-review.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(md))

    txt = ['# Intent contracts', '', '> Every function below carries a stated intent. '
           'Treat the intent as the requirement and the code as one attempt at it.', '']
    for status, e in rows:
        if status == 'ORPHANED':
            continue
        txt.append(f'- `{e["symbol"]}` ({e["lang"]}, {status}): {e["intent"]}')
        txt += [f'  - must: {inv}' for inv in e['invariants']]
    with open(os.path.join(out_dir, 'llms-intent.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(txt) + '\n')

    for status, e in rows:
        print(f'{status:<13} {e["symbol"]}')
    print(f'-- {len(queue)} of {len(rows)} need review; report in {out_dir}')
    return 1 if queue else 0


def _git_user() -> str:
    try:
        name = subprocess.run(['git', 'config', 'user.name'], capture_output=True, text=True).stdout.strip()
    except OSError:
        name = ''
    return name or os.environ.get('USER') or os.environ.get('USERNAME') or 'unknown'


def approve(lock: str, symbols: list[str], everything: bool, by: str) -> int:
    data = load(lock)
    data['hasher'] = hasher()
    when = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()
    entries = {e['symbol']: e for e in collect()}
    targets = list(entries) if everything else symbols
    for s in targets:
        for sid in entries.get(s, {}).get('serves', []):
            if sid not in BLUEPRINTS:
                sys.exit(f'{s} serves {sid}, but no blueprint document marks that section')
    for s in targets:
        if s not in entries:
            sys.exit(f'unknown symbol: {s}')
        e = entries[s]
        data['approved'][s] = {k: e[k] for k in ('code_hash', 'contract_hash', 'intent', 'invariants')}
        data['approved'][s]['relies_on'] = {c: entries[c]['contract_hash'] for c in e['relies_on']}
        data['approved'][s]['serves'] = {b: BLUEPRINTS[b]['hash'] for b in e.get('serves', [])}
        for b in e.get('serves', []):
            data.setdefault('blueprints', {})[b] = {k: BLUEPRINTS[b][k] for k in ('file', 'hash', 'text')}
        data['approved'][s]['approved_by'] = by
        data['approved'][s]['approved_at'] = when
        print(f'approved {s}')
    save(lock, data)
    return 0


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['report', 'approve'])
    ap.add_argument('symbols', nargs='*')
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--src', nargs='+', default=['.'], help='files or folders to scan (default: .)')
    ap.add_argument('--lock', default='intent-lock.json')
    ap.add_argument('--out-dir', default='intent-out')
    ap.add_argument('--by', help='who is approving (default: git config user.name)')
    a = ap.parse_args()
    ap_by = a.by or _git_user()
    lock_path = os.path.abspath(a.lock)
    SOURCES[:] = [os.path.abspath(s) for s in a.src]
    ROOT = os.path.dirname(lock_path)
    os.chdir(ROOT)
    SOURCES[:] = [os.path.relpath(s, ROOT) for s in SOURCES]
    sys.exit(report(lock_path, os.path.abspath(os.path.join(ROOT, a.out_dir)) if not os.path.isabs(a.out_dir) else a.out_dir)
             if a.cmd == 'report' else approve(lock_path, a.symbols, a.all, ap_by))
