#!/usr/bin/python3 -I
# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""The rules file of the desktop part, at the text level and in plain Lua with a stand-in for Hyprland's `hl` and
Omarchy's `o` (no Hyprland is started). Checks: the file is Lua and writes one global, its mark; a text value comes back
from the file's Lua string as it went in; it names no phone and no size
of one screen; the keys it binds are the keys of the desktop part's table, and Q is not among them; the switch off puts
no shortcut in; the keys the person has bound are not bound; a missing function or table leaves its part out without an
error, and a failing one is named in the log while the others go on. Skipped with a line where `luac` or `lua` is not
installed."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import _lib as L  # noqa: E402
import desktop  # noqa: E402

WORK = Path(tempfile.mkdtemp(prefix="pk-desk-rules-"))
LUA = shutil.which("lua")
LUAC = shutil.which("luac")
PERSONS_KEY = "SUPER + CTRL + J"

# A stand-in for the parts of Hyprland's Lua that the rules use. Each call is printed as one tab-separated line.
HARNESS = r'''
local target, mode = arg[1], arg[2] or "full"
local function emit(...)
  local t = {}
  for i = 1, select("#", ...) do t[i] = tostring((select(i, ...))) end
  print(table.concat(t, "\t"))
end
local function handle(keys)
  return { set_enabled = function(self, v) emit("ENABLED", keys, tostring(v)) end }
end
local function rule(t)
  if t["hyprbars:no_bar"] then emit("NOBAR", t.match.class) end
  if t.match and t.match.title then
    emit("RULE", t.match.class or "", t.match.title, tostring(t.no_initial_focus or false))
  end
  return { set_enabled = function(self, v) emit("RULE_ENABLED", t.match.class, tostring(v)) end }
end
local function fake_hl()
  return {
    on = function(event, f) end,
    window_rule = rule,
    bind = function(keys, press, opts) emit("BIND", keys, opts and opts.description or ""); return handle(keys) end,
    unbind = function(keys) end,
    get_windows = function() return {} end,
    get_active_window = function() return nil end,
    timer = function(f, t) end,
    exec_cmd = function(c) end,
    dispatch = function(d) end,
    dsp = { focus = function() return {} end,
            group = { prev = function() return {} end, next = function() return {} end },
            window = { resize = function() return {} end, move = function() return {} end },
            send_key_state = function() return {} end, global = function() return {} end },
    plugin = {},
  }
end
if mode == "no-hl" then
  hl, o = nil, nil
else
  hl = fake_hl()
  if mode == "hyprbars" then hl.plugin = { hyprbars = {} } end
  if mode == "no-plugin" then hl.plugin = nil end
  if mode == "rule-fails" then hl.window_rule = function() error("no window rules in this version") end end
  if mode == "no-omarchy" then o = nil else
    o = { window = function(match, rules)
            emit("WINDOW", match.class, match.title or "", rules.size[1], rules.size[2], rules.move[1],
                 rules.move[2], rules.rounding)
          end,
          bind_commands = {}, bind_expressions = {} }
  end
end
dofile(target)
'''


def rules(keys_on, left=()):
    return desktop.rules_file(keys_on, set(left), desktop.TEXT, list(desktop.COMMANDS))


def run_lua(source, mode="full"):
    """The file in plain Lua with the stand-in: (the printed lines split at tabs, or None, the error text)."""
    harness = WORK / "harness.lua"
    harness.write_text(HARNESS)
    target = WORK / "rules.lua"
    target.write_text(source)
    done = subprocess.run([LUA, str(harness), str(target), mode], capture_output=True, text=True, timeout=20,
                          stdin=subprocess.DEVNULL)
    lines = [x.split("\t") for x in done.stdout.splitlines()]
    return (lines if done.returncode == 0 else None), done.stderr


def by_tag(lines):
    found = {}
    for row in lines or ():
        found.setdefault(row[0], []).append(row[1:])
    return found


def main():
    full = rules(True, {PERSONS_KEY})
    off = rules(False)
    if LUAC:
        for name, text in (("on", full), ("off", off)):
            path = WORK / f"{name}.lua"
            path.write_text(text)
            done = subprocess.run([LUAC, "-p", str(path)], capture_output=True, text=True, timeout=20)
            L.check(f"the file with the switch {name} is Lua without a syntax error", done.returncode == 0,
                    done.stderr.strip()[:200])
        path = WORK / "on.lua"
        # -o into the work folder: without it luac writes luac.out into the folder the test runs from
        listing = subprocess.run([LUAC, "-l", "-l", "-o", str(WORK / "out.luac"), str(path)], capture_output=True,
                                 text=True, timeout=20).stdout
        writes = [x for x in listing.splitlines() if "SETTABUP" in x and "_ENV" in x]
        L.check("the one global written is the rules file's mark, and no other (SETTABUP on _ENV)",
                len(writes) == 1 and f'"{desktop.RULES_MARK}"' in writes[0], writes[:3])
    else:
        print("not run  luac is not installed: the syntax and the globals are not checked here")

    named = [w for w in ("@", "414", "896") if w in full]
    L.check("no place holder of a phone name and no pixel size of one screen in the file", not named, named)
    L.check("the first size and place are expressions of the monitor",
            "monitor_h*0.416" in full and "monitor_w-monitor_h*0.416-8" in full)
    L.check("the first corner value is small (the service sets the real one)", "rounding = 12," in full)
    L.check("the lock card's title is the public one", '"Pocketside lock"' in full)
    L.check("Q is not in the file (an option adds it later)", "SUPER + CTRL + Q" not in full)
    L.check("the switch off puts no shortcut in the file",
            "togglePanelAt" not in off and "pocketside screen toggle" not in off and "photo grab" not in off)

    if not LUA:
        print("not run  lua is not installed: the rules are not run with a stand-in")
        return
    text_keys = set(desktop.TEXT)
    lines, err = run_lua(full)
    L.check("the file loads in Lua with the stand-in, without an error", lines is not None, err[-300:])
    seen = by_tag(lines)
    windows = seen.get("WINDOW", [])
    L.check("three windows get the rules: the phone, its app window, the lock card",
            [w[0] for w in windows] == ["^pocketside$", "^pocketside-app$", "^org\\.quickshell$"], windows)
    L.check("the lock card's title lets it come back by itself, with ' is back'",
            any(w[1] == "^Pocketside lock( is back)?$" for w in windows), windows)
    L.check("the windows' first size and place are the monitor's expressions",
            all(w[2:4] == ["monitor_h*0.416", "monitor_h*0.9"] for w in windows), windows[:1])
    binds = {row[0]: row[1] for row in seen.get("BIND", [])}
    expected = text_keys - {PERSONS_KEY}
    L.check("the keys bound are the table's keys, all but the one the person has", set(binds) == expected,
            sorted(set(binds) ^ expected))
    L.check("each bind carries its description from the table", all(binds[k] == desktop.TEXT[k] for k in binds),
            [k for k in binds if binds[k] != desktop.TEXT[k]][:3])
    enabled = {row[0]: row[1] for row in seen.get("ENABLED", [])}
    L.check("Up and Down start off: they work only while the phone is the active window",
            enabled.get("SUPER + CTRL + UP") == "false" and enabled.get("SUPER + CTRL + DOWN") == "false", enabled)
    quiet = [r for r in seen.get("RULE", []) if r[1] != "" and r[2] == "true"]
    L.check("the 'is back' windows and the lock card that comes by itself are quiet at start", len(quiet) == 3,
            seen.get("RULE", []))
    L.check("no title bar rule without Omarchy's title bars", "NOBAR" not in seen, seen.get("NOBAR"))

    lines, err = run_lua(full, "hyprbars")
    nobar = sorted(r[0] for r in by_tag(lines).get("NOBAR", []))
    L.check("with Omarchy's title bars, the phone's two windows lose theirs (and no other)",
            nobar == ["^pocketside$", "^pocketside-app$"], nobar)

    lines, err = run_lua(rules(True), "no-hl")
    L.check("no hl at all: the file loads, no error, nothing is bound or ruled",
            lines == [] and not err.strip(), err[-200:])
    lines, err = run_lua(full, "no-omarchy")
    seen = by_tag(lines)
    L.check("no o: the windows part is left out, the keyboard and the keys go on",
            lines is not None and "WINDOW" not in seen and len(seen.get("BIND", [])) == len(expected), err[-200:])
    lines, err = run_lua(full, "no-plugin")
    L.check("no hl.plugin: the file loads and the windows still get their rules",
            lines is not None and len(by_tag(lines).get("WINDOW", [])) == 3, err[-200:])
    lines, err = run_lua(full, "rule-fails")
    L.check("a failing window rule: the keyboard is left out, named in the log, the keys still go on",
            lines is not None and len(by_tag(lines).get("BIND", [])) == len(expected) and "keyboard left out" in err,
            err[-200:])


def literals():
    """A text from the person's side (a description from an option, or a bind's own text) goes into the rules file as a
    Lua string: each one must come back byte for byte, whatever it holds: quotes, backslashes, line breaks, other control
    characters, a lone surrogate (which becomes the replacement character). The file with such a text must still be Lua."""
    nasty = ('line one\nline two\r\n\tTab "quoted" \\ back\\slash $x `y` 100%\x00nul\x1bescape\x7fdel'
             " \u2028 \U0001F600 \ud800 end")
    expected = nasty.replace("\ud800", "\N{REPLACEMENT CHARACTER}").encode("utf-8")
    if LUA:
        literal = WORK / "literal.lua"
        literal.write_text(f"io.write({desktop.lua(nasty)})", encoding="utf-8")
        done = subprocess.run([LUA, str(literal)], capture_output=True, timeout=20, stdin=subprocess.DEVNULL)
        L.check("a text with quotes, backslashes and control characters is the same Lua string as it went in",
                done.returncode == 0 and done.stdout == expected, (done.stderr or b"")[-200:])
    if LUAC:
        path = WORK / "nasty.lua"
        texts = {**desktop.TEXT, "SUPER + CTRL + J": nasty}
        path.write_text(desktop.rules_file(True, set(), texts, list(desktop.COMMANDS)), encoding="utf-8")
        done = subprocess.run([LUAC, "-p", str(path)], capture_output=True, text=True, timeout=20)
        L.check("the rules file with such a description is still Lua without a syntax error", done.returncode == 0,
                done.stderr.strip()[:200])
    else:
        print("not run  luac is not installed: the text values are not checked")


if __name__ == "__main__":
    try:
        main()
        literals()
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
    L.finish()
