#
# snapWONDERS Intent Lock — lock the intent of a function to its code
#
# Copyright (c) 2026 Golden Software Engineers Pty Ltd (snapWONDERS). MIT Licensed — see LICENSE.
# Author: Kenneth Springer @ snapWONDERS <kenneth@snapwonders.com> (https://kennethbspringer.au)
#

"""Tests for the checker itself. Run: python -m unittest discover -s tests"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(REPO, 'python', 'intent_lock.py')
HAS_TS = shutil.which('node') is not None and os.path.exists(os.path.join(REPO, 'typescript', 'node_modules', 'typescript'))
HAS_PHP = shutil.which('php') is not None and os.path.exists(os.path.join(REPO, 'php', 'vendor', 'autoload.php'))

HEADER = f"import sys\nsys.path.insert(0, {os.path.join(REPO, 'python')!r})\nfrom intent_contracts import intent\n\n"


class Project:
    def __init__(self) -> None:
        self.dir = tempfile.mkdtemp()

    def write(self, rel: str, text: str, py: bool = False) -> None:
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write((HEADER if py else '') + textwrap.dedent(text).lstrip('\n'))

    def run(self, *args: str, cwd: str | None = None, lock: str = 'intent-lock.json') -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, TOOL, *args, '--src', '.', '--lock', lock],
                              cwd=cwd or self.dir, capture_output=True, text=True, encoding='utf-8')

    def statuses(self, **kw) -> dict[str, str]:
        out = self.run('report', **kw).stdout
        return {p[1]: p[0] for p in (l.split() for l in out.splitlines()) if len(p) == 2 and '::' in p[1]}

    def lock(self) -> dict:
        with open(os.path.join(self.dir, 'intent-lock.json'), encoding='utf-8') as f:
            return json.load(f)

    def close(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)


class CheckerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.p = Project()

    def tearDown(self) -> None:
        self.p.close()

    def test_other_decorators_are_part_of_the_code(self):
        self.p.write('app.py', '''
            def login_required(f): return f

            @login_required
            @intent(intent='Only signed-in users can see the page.')
            def page(): return 'ok'
            ''', py=True)
        self.p.run('approve', '--all')
        self.p.write('app.py', '''
            def login_required(f): return f

            @intent(intent='Only signed-in users can see the page.')
            def page(): return 'ok'
            ''', py=True)
        self.assertEqual(self.p.statuses()['app.py::page'], 'CODE_DRIFT')

    def test_method_calls_on_other_objects_are_not_links(self):
        self.p.write('app.py', '''
            class A:
                @intent(intent='Get a value.')
                def get(self, k): return k

            @intent(intent='Read a key from a dict.')
            def read(d): return d.get('k')
            ''', py=True)
        self.p.run('approve', '--all')
        lock = self.p.lock()
        self.assertEqual(lock['approved']['app.py::read']['relies_on'], {})

    def test_self_calls_are_links(self):
        self.p.write('app.py', '''
            class Cart:
                @intent(intent='Rate.')
                def rate(self): return 0.1

                @intent(intent='Total after rate.')
                def total(self, x): return x * (1 - self.rate())
            ''', py=True)
        self.p.run('approve', '--all')
        lock = self.p.lock()
        self.assertIn('app.py::Cart.rate', lock['approved']['app.py::Cart.total']['relies_on'])

    def test_symbols_do_not_depend_on_the_current_folder(self):
        self.p.write('src/app.py', '''
            @intent(intent='Say hello.')
            def hello(): return 'hi'
            ''', py=True)
        self.p.run('approve', '--all')
        sub = os.path.join(self.p.dir, 'src')
        out = subprocess.run([sys.executable, TOOL, 'report', '--src', '.', '--lock', '../intent-lock.json'],
                             cwd=sub, capture_output=True, text=True, encoding='utf-8').stdout
        self.assertIn('VERIFIED      src/app.py::hello', out)

    def test_approval_records_who_and_when(self):
        self.p.write('app.py', '''
            @intent(intent='Say hello.')
            def hello(): return 'hi'
            ''', py=True)
        self.p.run('approve', '--all', '--by', 'Reviewer Name')
        entry = self.p.lock()['approved']['app.py::hello']
        self.assertEqual(entry['approved_by'], 'Reviewer Name')
        self.assertTrue(entry['approved_at'])

    @unittest.skipUnless(HAS_TS, 'Node and typescript/node_modules needed')
    def test_typescript_contracts_are_scanned_and_hashed_like_python(self):
        self.p.write('a.py', '''
            @intent(intent='Same rule.', invariants=['One.', 'Two.'])
            def f(): return 1
            ''', py=True)
        self.p.write('a.ts', '''
            import { intent } from './intent';
            export class A {
              @intent({ intent: 'Same rule.', invariants: ['One.', 'Two.'], serves: [] })
              static f(): number { return 1; }
            }
            ''')
        self.p.run('approve', '--all')
        lock = self.p.lock()['approved']
        self.assertEqual(lock['a.py::f']['contract_hash'], lock['a.ts::A.f']['contract_hash'])

    @unittest.skipUnless(HAS_TS and HAS_PHP, 'Node, typescript/node_modules, PHP and php/vendor needed')
    def test_same_contract_text_gives_same_intent_fingerprint_in_all_three_languages(self):
        text, rules = 'Rabatt für eine Bestellung, höchstens 30 % — "VIP" inklusive.', ['Ein / zwei.', 'Drei: vier.']
        self.p.write('a.py', f'''
            @intent(intent={text!r}, invariants={rules!r})
            def f(): return 1
            ''', py=True)
        self.p.write('a.ts', '''
            export class A {
              @intent({ intent: %s, invariants: [%s] })
              static f(): number { return 1; }
            }
            ''' % (json.dumps(text), ', '.join(json.dumps(r) for r in rules)))
        self.p.write('A.php', '''<?php
            final class A {
                #[IntentContract(intent: %s, invariants: [%s])]
                public function f(): int { return 1; }
            }
            ''' % (repr(text), ', '.join(repr(r) for r in rules)))
        self.p.run('approve', '--all')
        lock = self.p.lock()['approved']
        hashes = {lock[s]['contract_hash'] for s in ('a.py::f', 'a.ts::A.f', 'A.php::A::f')}
        self.assertEqual(len(hashes), 1, lock)

    @unittest.skipUnless(HAS_TS, 'Node and typescript/node_modules needed')
    def test_typescript_unknown_field_is_a_clear_error(self):
        self.p.write('a.ts', '''
            export class A {
              @intent({ intnt: 'Typo in the field name.' })
              static f(): number { return 1; }
            }
            ''')
        r = self.p.run('report')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('unknown @intent field "intnt"', r.stdout + r.stderr)

    @unittest.skipUnless(HAS_TS, 'Node and typescript/node_modules needed')
    def test_typescript_other_decorators_are_part_of_the_code(self):
        body = '''
            export class A {
              %s
              @intent({ intent: 'Logged.' })
              static f(): number { return 1; }
            }
            '''
        self.p.write('a.ts', body % '@logged')
        self.p.run('approve', '--all')
        self.p.write('a.ts', body % '')
        self.assertEqual(self.p.statuses()['a.ts::A.f'], 'CODE_DRIFT')

    @unittest.skipUnless(HAS_PHP, 'PHP and php/vendor needed')
    def test_php_unknown_argument_is_a_clear_error(self):
        self.p.write('A.php', '''<?php
            final class A {
                #[IntentContract(intnt: 'Typo in the field name.')]
                public function f(): int { return 1; }
            }
            ''')
        r = self.p.run('report')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('unknown IntentContract argument "intnt"', r.stdout + r.stderr)

    @unittest.skipUnless(HAS_PHP, 'PHP and php/vendor needed')
    def test_php_other_attributes_are_part_of_the_code(self):
        body = '''<?php
            final class A {
                %s
                #[IntentContract(intent: 'Admins only.')]
                public function f(): int { return 1; }
            }
            '''
        self.p.write('A.php', body % "#[IsGranted('ROLE_ADMIN')]")
        self.p.run('approve', '--all')
        self.p.write('A.php', body % '')
        self.assertEqual(self.p.statuses()['A.php::A::f'], 'CODE_DRIFT')


class BlueprintTest(unittest.TestCase):
    BP = '''
        # Rules
        <!-- intent-id: rules#a -->
        Rule A text.
        <!-- /intent-id -->
        Notes that are not part of any rule.
        <!-- intent-id: rules#b -->
        Rule B text.
        <!-- /intent-id -->
        '''

    def setUp(self) -> None:
        self.p = Project()
        self.p.write('rules.md', self.BP)
        self.p.write('app.py', '''
            @intent(intent='Does A.', serves=['rules#a'])
            def a(): return 1

            @intent(intent='Does B.', serves=['rules#b'])
            def b(): return 2

            @intent(intent='Glue, serves nothing.')
            def c(): return 3
            ''', py=True)
        self.p.run('approve', '--all')

    def tearDown(self) -> None:
        self.p.close()

    def test_lock_records_section_hashes_and_text(self):
        lock = self.p.lock()
        self.assertEqual(set(lock['approved']['app.py::a']['serves']), {'rules#a'})
        self.assertEqual(lock['blueprints']['rules#a']['text'], 'Rule A text.')

    def test_changed_section_flags_only_its_functions(self):
        self.p.write('rules.md', self.BP.replace('Rule A text.', 'Rule A, reworded.'))
        s = self.p.statuses()
        self.assertEqual((s['app.py::a'], s['app.py::b'], s['app.py::c']), ('BLUEPRINT_CHANGED', 'VERIFIED', 'VERIFIED'))
        with open(os.path.join(self.p.dir, 'intent-out', 'intent-review.md'), encoding='utf-8') as f:
            review = f.read()
        self.assertIn('Blueprint section changed - `rules#a`', review)
        self.assertIn('**Was:** Rule A text.', review)

    def test_notes_outside_sections_and_rewrapping_change_nothing(self):
        self.p.write('rules.md', self.BP.replace('Notes that are not', 'Other notes, not').replace('Rule B text.', 'Rule B\n        text.'))
        self.assertEqual(set(self.p.statuses().values()), {'VERIFIED'})

    def test_adding_a_served_section_needs_approval(self):
        self.p.write('app.py', '''
            @intent(intent='Does A.', serves=['rules#a', 'rules#b'])
            def a(): return 1

            @intent(intent='Does B.', serves=['rules#b'])
            def b(): return 2

            @intent(intent='Glue, serves nothing.')
            def c(): return 3
            ''', py=True)
        self.assertEqual(self.p.statuses()['app.py::a'], 'BLUEPRINT_CHANGED')

    def test_markers_quoted_in_code_are_not_sections(self):
        self.p.write('guide.md', '''
            Write a rule like `<!-- intent-id: x#y -->` and close it.

            ```markdown
            <!-- intent-id: example#quoted -->
            Not a real rule.
            <!-- /intent-id -->
            ```
            ''')
        self.assertEqual(set(self.p.statuses().values()), {'VERIFIED'})

    def test_unknown_section_cannot_be_approved(self):
        self.p.write('app.py', '''
            @intent(intent='Does A.', serves=['rules#nope'])
            def a(): return 1
            ''', py=True)
        r = self.p.run('approve', '--all')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('no blueprint document marks that section', r.stdout + r.stderr)


class DemoTest(unittest.TestCase):
    def test_the_article_demo_passes(self):
        r = subprocess.run([sys.executable, os.path.join(REPO, 'demo', 'run_demo.py')],
                           capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == '__main__':
    unittest.main()
