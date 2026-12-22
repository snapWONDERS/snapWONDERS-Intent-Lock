//
// snapWONDERS Intent Lock — lock the intent of a function to its code
//
// Copyright (c) 2026 Golden Software Engineers Pty Ltd (snapWONDERS). MIT Licensed — see LICENSE.
// Author: Kenneth Springer @ snapWONDERS <kenneth@snapwonders.com> (https://kennethbspringer.au)
//

// TypeScript scanner (experimental): lists @intent decorators and a comment-free AST fingerprint per method.
// Needs the TypeScript compiler (Apache-2.0), e.g. a global npm install; never a project dependency.
// node typescript/scan_ts.cjs <file.ts> [path-to-typescript]
const ts=require(process.argv[3] || 'typescript');const fs=require('fs');
const sf=ts.createSourceFile('p.ts',fs.readFileSync(process.argv[2],'utf8'),ts.ScriptTarget.ES2022,true);
function canon(n){ if(ts.isDecorator(n)) return null; const kids=[]; ts.forEachChild(n,c=>{const k=canon(c); if(k) kids.push(k);}); return [ts.SyntaxKind[n.kind], (ts.isIdentifier(n)||ts.isNumericLiteral(n)||ts.isStringLiteral(n))?n.text:undefined, kids]; }
function walk(n){ if(ts.isMethodDeclaration(n)){ const d=ts.getDecorators(n)||[]; d.forEach(x=>console.log('decorator:', x.expression.expression.getText())); console.log('hash:', require('crypto').createHash('sha256').update(JSON.stringify(canon(n))).digest('hex').slice(0,16)); } ts.forEachChild(n,walk);} walk(sf);