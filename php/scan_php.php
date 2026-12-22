<?php

/*
 * snapWONDERS Intent Lock — lock the intent of a function to its code
 *
 * Copyright (c) 2026 Golden Software Engineers Pty Ltd (snapWONDERS). MIT Licensed — see LICENSE.
 * Author: Kenneth Springer @ snapWONDERS <kenneth@snapwonders.com> (https://kennethbspringer.au)
 */

declare(strict_types=1);

/**
 * Static scanner for #[IntentContract] - prints the same JSON entries as intent_contracts.py.
 *
 *   php php/scan_php.php <file-or-dir> ...
 *
 * code_hash: sha256 of the method's AST (nikic/php-parser, BSD-3-Clause; run composer install in php/)
 * with attributes, doc comments, comments and source positions removed. Formatting and comments
 * are therefore not a change; renaming a variable or altering an operator is.
 * contract_hash: sha256 of the intent + invariants text, encoded exactly as the Python side
 * encodes it, so both languages land in one lock file.
 */

use PhpParser\Node;
use PhpParser\NodeTraverser;
use PhpParser\NodeVisitor\NameResolver;
use PhpParser\NodeVisitorAbstract;
use PhpParser\ParserFactory;

$autoload = null;
for ($d = __DIR__; $d !== dirname($d); $d = dirname($d)) {
    if (is_file($d . '/vendor/autoload.php')) { $autoload = $d . '/vendor/autoload.php'; break; }
}
if ($autoload === null) { fwrite(STDERR, "vendor/autoload.php not found - run composer install\n"); exit(2); }
require $autoload;

function ic_sha(string $s): string { return substr(hash('sha256', $s), 0, 16); }

/** Same bytes as Python json.dumps({'intent':..,'invariants':..}, ensure_ascii=False). */
function ic_contract_hash(string $intent, array $invariants): string
{
    $j = json_encode(['intent' => $intent, 'invariants' => array_values($invariants)], JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    // Python's default separators are ', ' and ': '. Re-space outside strings to match.
    $out = ''; $in = false; $esc = false;
    foreach (str_split($j) as $ch) {
        $out .= $ch;
        if ($in) { if ($esc) { $esc = false; } elseif ($ch === '\\') { $esc = true; } elseif ($ch === '"') { $in = false; } continue; }
        if ($ch === '"') { $in = true; } elseif ($ch === ',' || $ch === ':') { $out .= ' '; }
    }
    return ic_sha($out);
}

/** Canonical form of a node: type + sub-nodes, no attributes (positions, comments). */
function ic_canon(mixed $v): mixed
{
    if ($v instanceof Node) {
        $o = ['_' => $v->getType()];
        foreach ($v->getSubNodeNames() as $n) {
            $sub = $v->$n;
            if ($n === 'attrGroups') {                          // the contract itself is not code; other attributes are
                $sub = array_values(array_filter(array_map(function ($g) {
                    $g = clone $g;
                    $g->attrs = array_values(array_filter($g->attrs, fn ($a) => $a->name->getLast() !== 'IntentContract'));
                    return $g;
                }, $sub), fn ($g) => $g->attrs !== []));
            }
            $o[$n] = ic_canon($sub);
        }
        return $o;
    }
    if (is_array($v)) {
        // A comment with no statement after it parses as Stmt\Nop: it is not code.
        return array_values(array_map('ic_canon', array_filter($v, fn ($x) => !$x instanceof Node\Stmt\Nop)));
    }
    return $v;
}

function ic_literal(Node\Expr $e): mixed
{
    if ($e instanceof Node\Scalar\String_) { return $e->value; }
    if ($e instanceof Node\Expr\ConstFetch && strtolower($e->name->toString()) === 'null') { return null; }
    if ($e instanceof Node\Expr\Array_) { return array_map(fn ($i) => ic_literal($i->value), $e->items); }
    throw new RuntimeException('contract arguments must be literals (the scanner never runs code)');
}

function ic_scan_file(string $path, string $root): array
{
    $code = (string) file_get_contents($path);
    $ast = (new ParserFactory())->createForHostVersion()->parse($code);
    $t = new NodeTraverser();
    $t->addVisitor(new NameResolver());
    $ast = $t->traverse($ast);
    $rel = str_replace('\\', '/', substr(realpath($path), strlen(realpath($root)) + 1));

    $v = new class ($rel) extends NodeVisitorAbstract {
        public array $found = [];
        private string $class = '';
        public function __construct(private string $rel) {}
        public function enterNode(Node $n) {
            if ($n instanceof Node\Stmt\ClassLike && $n->name !== null) { $this->class = $n->name->toString() . '::'; }
            if (!$n instanceof Node\Stmt\ClassMethod && !$n instanceof Node\Stmt\Function_) { return null; }
            foreach ($n->attrGroups as $g) {
                foreach ($g->attrs as $a) {
                    if ($a->name->getLast() !== 'IntentContract') { continue; }
                    $args = ['intent' => null, 'invariants' => [], 'ensures' => null, 'serves' => []];
                    $pos = ['intent', 'invariants', 'ensures', 'serves'];
                    foreach ($a->args as $i => $arg) {
                        $key = $arg->name?->toString() ?? ($pos[$i] ?? null);
                        if (!array_key_exists((string) $key, $args)) {
                            throw new RuntimeException(sprintf('%s line %d: unknown IntentContract argument "%s" (expected intent, invariants, ensures, serves)', $this->rel, $a->getStartLine(), $key));
                        }
                        $args[$key] = ic_literal($arg->value);
                    }
                    if (!is_string($args['intent']) || $args['intent'] === '') {
                        throw new RuntimeException(sprintf('%s line %d: IntentContract needs an intent', $this->rel, $a->getStartLine()));
                    }
                    $calls = [];
                    $cls = rtrim($this->class, ':');
                    foreach ((new PhpParser\NodeFinder())->find($n->stmts ?? [], fn ($c) => $c instanceof Node\Expr\FuncCall || $c instanceof Node\Expr\StaticCall || $c instanceof Node\Expr\MethodCall) as $c) {
                        $h = null;
                        if ($c instanceof Node\Expr\FuncCall && $c->name instanceof Node\Name) {
                            $h = $c->name->getLast();
                        } elseif ($c instanceof Node\Expr\StaticCall && $c->class instanceof Node\Name && $c->name instanceof Node\Identifier) {
                            $owner = in_array(strtolower($c->class->toString()), ['self', 'static'], true) ? $cls : $c->class->getLast();
                            $h = $owner . '.' . $c->name->toString();
                        } elseif ($c instanceof Node\Expr\MethodCall && $c->var instanceof Node\Expr\Variable && $c->var->name === 'this' && $c->name instanceof Node\Identifier) {
                            $h = $cls . '.' . $c->name->toString();
                        }
                        if ($h !== null) { $calls[$h] = true; }
                    }
                    ksort($calls);
                    $this->found[] = [
                        'calls' => array_keys($calls),
                        'symbol' => $this->rel . '::' . ($n instanceof Node\Stmt\ClassMethod ? $this->class : '') . $n->name->toString(),
                        'lang' => 'php',
                        'file' => $this->rel,
                        'line' => $n->getStartLine(),
                        'intent' => $args['intent'],
                        'invariants' => $args['invariants'],
                        'has_ensures' => $args['ensures'] !== null,
                        'serves' => (function (array $s) { sort($s); return array_values($s); })((array) $args['serves']),
                        'code_hash' => ic_sha(json_encode(ic_canon($n))),
                        'contract_hash' => ic_contract_hash($args['intent'], $args['invariants']),
                    ];
                }
            }
            return null;
        }
    };
    $t2 = new NodeTraverser();
    $t2->addVisitor($v);
    $t2->traverse($ast);
    return $v->found;
}

$root = getcwd();
$all = [];
set_exception_handler(function (Throwable $e) { fwrite(STDERR, $e->getMessage() . "\n"); exit(1); });
foreach (array_slice($argv, 1) as $p) {
    $files = is_dir($p)
        ? array_filter(iterator_to_array(new RecursiveIteratorIterator(new RecursiveDirectoryIterator($p, FilesystemIterator::SKIP_DOTS))), fn ($f) => str_ends_with((string) $f, '.php') && !preg_match('~[\\\\/](vendor|node_modules)[\\\\/]~', (string) $f))
        : [$p];
    foreach ($files as $f) { array_push($all, ...ic_scan_file((string) $f, $root)); }
}
echo json_encode($all, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES), "\n";
