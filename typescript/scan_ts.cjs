//
// snapWONDERS Intent Lock — lock the intent of a function to its code
//
// Copyright (c) 2026 Golden Software Engineers Pty Ltd (snapWONDERS). MIT Licensed — see LICENSE.
// Author: Kenneth Springer @ snapWONDERS <kenneth@snapwonders.com> (https://kennethbspringer.au)
//

// Static scanner for TypeScript intent contracts. Never runs the code: it parses each .ts file with
// the TypeScript compiler API (Apache-2.0) and prints one JSON entry per @intent method, in the same
// shape as the Python and PHP scanners, for python/intent_lock.py to merge.
//
//   node typescript/scan_ts.cjs <file-or-folder>...
//
// The compiler is found as require('typescript') from this folder (run `npm install` in typescript/),
// or from the folder named in the INTENT_LOCK_TYPESCRIPT environment variable.

'use strict';
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

let ts;
try {
  ts = require(process.env.INTENT_LOCK_TYPESCRIPT || 'typescript');
} catch (e) {
  process.stderr.write('TypeScript compiler not found: run "npm install" in typescript/, or set INTENT_LOCK_TYPESCRIPT\n');
  process.exit(2);
}

const sha = (s) => crypto.createHash('sha256').update(s, 'utf8').digest('hex').slice(0, 16);

// Same bytes as Python's json.dumps({'intent': .., 'invariants': [..]}, ensure_ascii=False).
const contractHash = (intent, invariants) =>
  sha('{"intent": ' + JSON.stringify(intent) + ', "invariants": [' + invariants.map((s) => JSON.stringify(s)).join(', ') + ']}');

const isIntent = (d) => {
  const e = ts.isCallExpression(d.expression) ? d.expression.expression : d.expression;
  return (ts.isIdentifier(e) && e.text === 'intent') || (ts.isPropertyAccessExpression(e) && e.name.text === 'intent');
};

// Syntax tree with positions, comments and the @intent decorator left out. Literals as the parser
// reads them, so 0.30 and 0.3 are the same. Every other decorator is part of the code.
function canon(n) {
  if (ts.isDecorator(n) && isIntent(n)) return null;
  const kids = [];
  ts.forEachChild(n, (c) => { const k = canon(c); if (k) kids.push(k); });
  const text = ts.isIdentifier(n) || ts.isPrivateIdentifier(n) || ts.isNumericLiteral(n) || ts.isStringLiteral(n)
    || ts.isNoSubstitutionTemplateLiteral(n) ? n.text : undefined;
  return text === undefined ? [ts.SyntaxKind[n.kind], kids] : [ts.SyntaxKind[n.kind], text, kids];
}

function literal(node, where) {
  if (!node) return undefined;
  if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) return node.text;
  if (ts.isArrayLiteralExpression(node)) return node.elements.map((e) => literal(e, where));
  throw new Error(where + ': contract fields must be string or array-of-string literals (the scanner never runs code)');
}

function readContract(dec, where) {
  const call = dec.expression;
  const arg = ts.isCallExpression(call) ? call.arguments[0] : undefined;
  if (!arg || !ts.isObjectLiteralExpression(arg)) throw new Error(where + ': @intent needs an object literal');
  const out = { intent: undefined, invariants: [], serves: [] };
  for (const p of arg.properties) {
    if (!ts.isPropertyAssignment(p)) throw new Error(where + ': unsupported @intent property');
    const key = p.name.getText();
    if (!(key in out)) throw new Error(where + ': unknown @intent field "' + key + '" (expected intent, invariants, serves)');
    out[key] = literal(p.initializer, where);
  }
  if (typeof out.intent !== 'string' || out.intent === '') throw new Error(where + ': @intent needs an intent');
  return out;
}

function callHints(body, cls) {
  const hints = new Set();
  const visit = (n) => {
    if (ts.isCallExpression(n)) {
      const f = n.expression;
      if (ts.isIdentifier(f)) hints.add(f.text);
      else if (ts.isPropertyAccessExpression(f)) {
        const owner = f.expression.kind === ts.SyntaxKind.ThisKeyword ? cls
          : ts.isIdentifier(f.expression) && /^[A-Z]/.test(f.expression.text) ? f.expression.text : null;
        if (owner) hints.add(owner + '.' + f.name.text);
      }
    }
    ts.forEachChild(n, visit);
  };
  if (body) visit(body);
  return [...hints].sort();
}

function scanFile(file, root) {
  const rel = path.relative(root, file).split(path.sep).join('/');
  const sf = ts.createSourceFile(rel, fs.readFileSync(file, 'utf8'), ts.ScriptTarget.ES2022, true, ts.ScriptKind.TS);
  const found = [];
  const walk = (n, cls) => {
    if (ts.isClassDeclaration(n) && n.name) cls = n.name.text;
    if (ts.isMethodDeclaration(n) && cls) {
      const dec = (ts.getDecorators(n) || []).find(isIntent);
      if (dec) {
        const line = sf.getLineAndCharacterOfPosition(n.getStart(sf)).line + 1;
        const c = readContract(dec, rel + ':' + line);
        const name = n.name.getText(sf);
        found.push({
          calls: callHints(n.body, cls).filter((h) => h !== cls + '.' + name),
          symbol: rel + '::' + cls + '.' + name,
          lang: 'typescript',
          file: rel,
          line,
          intent: c.intent,
          invariants: c.invariants,
          has_ensures: false,
          serves: [...c.serves].sort(),
          code_hash: sha(JSON.stringify(canon(n))),
          contract_hash: contractHash(c.intent, c.invariants),
        });
      }
    }
    ts.forEachChild(n, (k) => walk(k, cls));
  };
  walk(sf, null);
  return found;
}

function files(p) {
  const st = fs.statSync(p);
  if (st.isFile()) return p.endsWith('.ts') && !p.endsWith('.d.ts') ? [p] : [];
  return fs.readdirSync(p).sort().flatMap((e) =>
    ['node_modules', 'vendor', '.git'].includes(e) ? [] : files(path.join(p, e)));
}

const root = process.cwd();
try {
  const out = process.argv.slice(2).flatMap(files).flatMap((f) => scanFile(f, root));
  process.stdout.write(JSON.stringify(out));
} catch (e) {
  process.stderr.write(e.message + '\n');
  process.exit(1);
}
