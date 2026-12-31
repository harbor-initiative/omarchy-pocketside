#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Tests bar/Safe.js with node: every helper is called with hostile input and must not throw; a state that is mutated
from the fixture, or broken JSON, must come out cut and checked: lists within their limits, names well formed, texts
plain, paths only where they may be. The random cases have a fixed seed, so a failure can be run again. A list of
fixed inputs says what must come out of them. Also bar/Lead.js: of the bars of several screens, one leads.
Usage: python3 -I tests/bar_safe.py [CASES]   (default 400)."""
import json
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "bar"))
import quick  # noqa: E402

CASES = int(sys.argv[1]) if len(sys.argv) > 1 else 400
SEED = 424242
SAFE = quick.ROOT / "bar" / "Safe.js"

# Node reads the cases and runs them against Safe.js; it prints the problems it found, one per line.
NODE = r"""
const vm = require('vm'), fs = require('fs');
const ctx = {};
vm.runInNewContext(fs.readFileSync(process.argv[2], 'utf8'), ctx);
const cases = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const problems = [];
const names = Object.keys(ctx).filter(k => typeof ctx[k] === 'function');
const SHAPES = { screen: ['closed', 'opening', 'open', 'locked'], photosState: ['idle', 'loading', 'ready', 'error'],
  needs: ['setup', 'update', 'start', 'reconnect'], kinds: ['file', 'text', 'link'] };
const NAME = /^[a-z]{2,12}$/;
function text(problem, value) { if (typeof value !== 'string') problem(); return value }

// ---------- what fixed inputs must give

function same(what, have, want) {
  if (JSON.stringify(have) !== JSON.stringify(want))
    problems.push(what + ': ' + JSON.stringify(have) + ', expected ' + JSON.stringify(want));
}
const RUN = '/run/user/1';
function state(more) { return ctx.parseState(JSON.stringify(Object.assign({ v: 1, time: 100 }, more)), RUN) }

// names go into a path: nothing but two to twelve small letters
for (const name of ['a.b', '..', '../x', 'a-b', 'a/b', 'a_b', 'Ab', 'a', 'abcdefghijklm', 'a1', '', 7, null])
  same('nameOk ' + JSON.stringify(name), ctx.nameOk(name), false);
same('nameOk ab', ctx.nameOk('ab'), true);
same('ready names', state({ ready: ['screen', '../x', 'a-b', 'abcdefghijklm', 'ring', 'ring'] }).ready, ['screen', 'ring']);
// unknown counts as locked
same('locked missing', state({}).locked, true);
for (const [given, want] of [[null, true], ['false', true], [0, true], [true, true], [false, false]])
  same('locked ' + JSON.stringify(given), state({ locked: given }).locked, want);
// only true says the phone is quiet
same('phone.quiet missing', state({ phone: {} }).phone.quiet, false);
for (const [given, want] of [[true, true], [false, false], ['true', false], ['false', false], [1, false], [{}, false],
                             [{ on: true }, false], [[true], false], [null, false]])
  same('phone.quiet ' + JSON.stringify(given), state({ phone: { quiet: given } }).phone.quiet, want);
// only true leaves the alerts part out
same('alerts_out missing', state({}).alerts_out, false);
for (const [given, want] of [[true, true], [false, false], ['true', false], [1, false], [null, false]])
  same('alerts_out ' + JSON.stringify(given), state({ alerts_out: given }).alerts_out, want);
// an alert's mark is only ever true: any other shape is false
for (const [given, want] of [[true, true], [false, false], [1, false], ['true', false], [{}, false], [[true], false],
                             [null, false], [undefined, false]])
  same('alert mark ' + JSON.stringify(given), state({ alerts: [{ mark: given }] }).alerts[0].mark, want);
// a time that is not in seconds is no time
for (const [given, want] of [[1798614195000, 0], [-5, 0], ['100', 0], [1798614195, 1798614195]])
  same('time ' + JSON.stringify(given), state({ time: given }).time, want);
same('a newer state', ctx.parseState('{"v":2,"time":1}'), { newer: true });
same('a newer state, too long to read', ctx.parseState('{"v": 3, "x":"' + 'y'.repeat(130000) + '"}'), { newer: true });
same('an old state, too long', ctx.parseState('{"v":1,"x":"' + 'y'.repeat(130000) + '"}'), { bad: true });
same('version as text', ctx.parseState('{"v":"2"}'), { bad: true });
// marks that turn the writing, and line separators, leave; a letter written as two halves stays whole
same('direction marks', ctx.str('a\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069b'), 'ab');
same('separators', ctx.str('a\u2028b\u2029c\u0085d\u0000e'), 'a b c d e');
same('cut before a pair', ctx.str('ab\ud834\udd1ecd', 3), 'ab');
same('cut after a pair', ctx.str('ab\ud834\udd1ecd', 4), 'ab\ud834\udd1e');
same('plain text is left alone', ctx.str('R&D <b>'), 'R&D <b>');
// a short name keeps short words, cuts long ones with an ellipsis, at a space past the middle, and never splits a symbol
same('short keeps a short name', ctx.short('Sam', 6), 'Sam');
same('short cuts a long word', ctx.short('Alexander', 6), 'Alexa\u2026');
same('short cuts at a space', ctx.short('Abcd Efghij', 6), 'Abcd\u2026');
same('short keeps a whole symbol', ctx.short('ab\ud834\udd1ecd', 4), 'ab\u2026');
same('short of odd input', ctx.short(null, 6), '');
same('short of a number', ctx.short(123, 6), '');
same('short default max', ctx.short('longword', 'x'), 'longw\u2026');
same('short cleans marks', ctx.short('a\u202eb', 6), 'ab');
// a thumbnail only from the runtime folder or a From phone folder
const thumbs = ['/etc/passwd', RUN + '/pocketside/thumbs/1.png', '/srv/From phone/a.jpg', RUN + '/other/1.png',
  RUN + '/pocketside/../1.png'];
same('thumbs', state({ photos: { items: thumbs.map(t => ({ id: 'a', thumb: t })) } }).photos.items.map(p => p.thumb),
  ['', thumbs[1], thumbs[2], '', '']);
// an option's own data: under its name, only while it is ready, and cut like the rest
const own = state({ ready: ['search', 'screen'], screen: { state: 'open' }, lock: { a: 1 },
  search: { state: 'ready', items: [{ id: 'f1', thumb: '/etc/x', path: '/etc/y' }], deep: { b: { c: { d: { e: 1 } } } },
    words: 'a\u202eb', many: new Array(500).fill(1) } });
same('own text', own.search.words, 'ab');
same('own list length', own.search.many.length, 100);
same('own depth', own.search.deep, { b: { c: { d: null } } });
same('own of an option that is not ready', own.lock, undefined);
same('own photo list', own.lists.search.items.map(p => [p.id, p.thumb, p.path]), [['f1', '', '']]);
same('a core name is not an option\'s', own.screen.state, 'open');
same('option.json', ctx.optionOf('{"title":"T","bar":["Tile","Nonsense","../x","Card"]}'),
  { title: 'T', places: ['Tile', 'Card'] });
for (const raw of ['', 'x', '[]', '{"bar":"Tile"}', 'null'])
  same('option.json ' + JSON.stringify(raw), ctx.optionOf(raw), { title: '', places: [] });

// ---------- the bars of several screens

const lead = {};
vm.runInNewContext(fs.readFileSync(process.argv[4], 'utf8').replace('.pragma library', ''), lead);
const one = { lead: false }, two = { lead: false }, three = { lead: false };
const leads = () => [one, two, three].map(m => m.lead);
lead.join(one); lead.join(two); lead.join(three); lead.join(two);
same('the first bar leads', leads(), [true, false, false]);
one.lead = false; lead.leave(one);
same('the next bar leads when it goes', leads().slice(1), [true, false]);
lead.leave(three);
same('one bar left', two.lead, true);

for (const c of cases) {
  const fail = (what) => problems.push(c.id + ': ' + what);
  for (const n of names) {
    try { ctx[n](...c.args) } catch (e) { fail('helper ' + n + ' threw ' + e.message) }
  }
  // Control characters, line separators and marks that turn the writing are gone.
  for (const a of c.args) {
    if (typeof a !== 'string') continue
    if (/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f\u0085\u2028\u2029\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/
      .test(ctx.str(a, 0))) fail('str left a control character')
  }
  // A picture path is below the runtime folder's own pocketside folder, or a file in a From phone folder, and nothing else.
  const pth = c.args[0]
  if (typeof pth === 'string' && ctx.thumbOk(pth, '/run/user/1')) {
    if (!(pth.indexOf('/run/user/1/pocketside/') === 0 || ctx.fromPhoneOk(pth))) fail('thumb outside the allowed folders')
  }
  if (typeof pth === 'string' && ctx.fromPhoneOk(pth) && !/\/From phone\/[^\/]+$/.test(pth)) fail('From phone path shape')
  let out;
  try { out = ctx.parseState(c.raw, '/run/user/1') } catch (e) { fail('parseState threw ' + e.message); continue }
  if (out === null || out.bad === true || out.newer === true) continue
  const max = ctx.MAX_TEXT, rows = ctx.MAX_ROWS;
  if (!Array.isArray(out.alerts) || out.alerts.length > rows) fail('alerts beyond ' + rows);
  if (!Array.isArray(out.ready) || out.ready.some(n => !NAME.test(n) && !ctx.CORE_READY.includes(n))) fail('ready name');
  for (const k of ['broken', 'impossible']) if (out[k].some(n => !NAME.test(n))) fail(k + ' name');
  for (const v of Object.values(out.on)) if (typeof v !== 'boolean') fail('on value not boolean');
  if (!SHAPES.screen.includes(out.screen.state)) fail('screen state');
  if (out.needs !== null && !SHAPES.needs.includes(out.needs.action) && out.needs.action !== null) fail('needs action');
  if (out.needs !== null && out.needs.text.length > max) fail('needs text too long');
  if (out.photos.items.length > 24) fail('photo items beyond 24');
  for (const p of out.photos.items) {
    if (typeof p.id !== 'string' || p.id.length > 200) fail('photo id');
    if (p.thumb !== '' && !ctx.thumbOk(p.thumb, '/run/user/1')) fail('thumb outside the allowed folders');
  }
  for (const a of out.alerts) {
    for (const k of ['id', 'app', 'title', 'text']) {
      if (typeof a[k] !== 'string') fail('alert ' + k + ' not a string');
      else if (a[k].length > max) fail('alert ' + k + ' beyond the limit');
    }
    if (a.reply !== undefined && typeof a.reply !== 'boolean') fail('alert reply not boolean');
  }
  for (const a of out.ask) if (!SHAPES.kinds.includes(a.kind) || !Number.isInteger(a.n) || a.n < 1) fail('ask row');
  if (out.phone.battery !== null && (typeof out.phone.battery !== 'number' || out.phone.battery < 0 || out.phone.battery > 100)) fail('battery');
  if (out.silenced.length > 100) fail('silenced beyond 100');
}
console.log(JSON.stringify({ cases: cases.length, functions: names.length, problems }));
"""

NASTY = ["<b>bold</b>", "&amp;", "a\u0000b", "a\u2028b", "\u2066x\u2069", "\u061c\u200f", "x\u0085y", "../../etc/passwd", "/From phone/a.jpg", "/From phone/",
         "__proto__", "constructor", "", " ", "\u202e", "Bad", "setup", "update", "ok", "1h", "resume",
         "/run/user/1/pocketside/x.png", "/tmp/x.png", "%s", "{{x}}", "\\n", "\"quote\"", "é€𝄞", "\u001b[31m"]


def nasty_string(rng):
    if rng.random() < 0.15:
        return "".join(rng.choice("<>&\"'\\ \t\nxyz") for _ in range(rng.randint(2000, 4000)))
    return rng.choice(NASTY)


def random_value(rng, depth=0):
    kinds = ["none", "bool", "int", "float", "string", "string", "list", "dict"]
    if depth > 2:
        kinds = ["none", "bool", "int", "string"]
    k = rng.choice(kinds)
    if k == "none":
        return None
    if k == "bool":
        return rng.random() < 0.5
    if k == "int":
        return rng.choice([0, 1, -1, 2, 7, 99, 10**9, -10**9, 4 * 10**9 + 1])
    if k == "float":
        return rng.choice([0.5, -0.0, 1e308, 1.5e9, 3.14])
    if k == "string":
        return nasty_string(rng)
    if k == "list":
        return [random_value(rng, depth + 1) for _ in range(rng.randint(0, 6))]
    keys = ["id", "name", "state", "kind", "action", "text", "__proto__", "pkg", "app", "x"]
    return {rng.choice(keys): random_value(rng, depth + 1) for _ in range(rng.randint(0, 4))}


def mutate(rng, obj):
    """Changes one or two places in the state with a random value, at any depth."""
    for _ in range(rng.randint(1, 2)):
        node = obj
        path = []
        while isinstance(node, (dict, list)) and node:
            key = rng.choice(list(node.keys()) if isinstance(node, dict) else range(len(node)))
            path.append(key)
            if rng.random() < 0.3:
                break
            node = node[key]
        if not path:
            continue
        parent = obj
        for key in path[:-1]:
            parent = parent[key]
        parent[path[-1]] = random_value(rng)
    return obj


def main():
    rng = random.Random(SEED)
    fixture = quick.load_state("many-alerts")["state"]
    cases = []
    for i in range(CASES):
        kind = rng.random()
        args = [random_value(rng) for _ in range(3)]
        if kind < 0.6:
            raw = json.dumps(mutate(rng, json.loads(json.dumps(fixture))))
        elif kind < 0.75:
            raw = rng.choice(["", "   ", "{", "[]", "null", "\"text\"", "{\"v\":2}", "{\"v\":1,\"alerts\":\"no\"}",
                              "{\"v\":1,\"phone\":[1,2]}", "{\"v\":1,\"ready\":[\"Bad\",\"ok\"]}", "x" * 130000])
        else:
            raw = json.dumps(random_value(rng))
        cases.append({"id": "case %d" % i, "raw": raw, "args": args})
    # The fixed cases: the plain line in the brief, and a few that were once broken by hand.
    cases += [
        {"id": "fixed nan", "raw": '{"v":1,"phone":{"battery":NaN}}', "args": [None, "x", -1]},
        {"id": "fixed path", "raw": json.dumps(fixture), "args": ["/From phone/../x", "/run/user/1", 0]},
        {"id": "fixed markup", "raw": json.dumps(dict(fixture, alerts=[dict(fixture["alerts"][0], title="<img src=x onerror=1>")])),
         "args": ["<b>", "&", 1e308]},
    ]

    work = quick.scratch()
    try:
        cases_file = Path(work, "cases.json")
        cases_file.write_text(json.dumps(cases), encoding="utf-8")
        script = Path(work, "check.js")
        script.write_text(NODE, encoding="utf-8")
        run = subprocess.run(["node", str(script), str(SAFE), str(cases_file), str(SAFE.parent / "Lead.js")],
                             capture_output=True, text=True, timeout=100)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if run.returncode != 0:
        print(run.stderr[-2000:])
        sys.exit(quick.finish(True, "node could not run Safe.js"))
    result = json.loads(run.stdout.strip().splitlines()[-1])
    for p in result["problems"][:40]:
        print("  " + p)
    print("cases: %d, helpers called: %d" % (result["cases"], result["functions"]))
    sys.exit(quick.finish(bool(result["problems"]), "Safe.js never throws and keeps every state within its limits (%d cases)" % result["cases"]))


if __name__ == "__main__":
    main()
