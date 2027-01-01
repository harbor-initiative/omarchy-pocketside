-- SPDX-License-Identifier: LicenseRef-MITNC-1.1
-- Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
-- The shortcuts, all with Super and Ctrl. Numbers are places on the phone, arrows are its swipes:
--   1 Home, 2 open apps, 3 all apps, 4 Settings, 5 screenshot on the phone
--   left Back, right the last app, down notifications (again: quick settings), up closes them
--   0 shows the phone and goes to it, or hides it: from anywhere
-- 1 to 5, left and right, up and down work only while the phone's window is the active one. Anywhere else 1 to 5 and
-- left and right do what Omarchy gives them; up and down have no bind at all there, so they reach the program.
-- A key that the person has bound in their own files is not bound here (LEFT_ALONE, from place()).

local function shortcuts()
  if not (hl and hl.bind and hl.unbind and hl.dispatch and hl.dsp and hl.dsp.send_key_state) then return end
  if not (hl.dsp.group and hl.dsp.focus and hl.exec_cmd and hl.get_active_window) then return end
  if not (hl.get_windows and hl.timer and hl.on) then return end

  local HOME = os.getenv("HOME") or ""
  -- the shell reads the command: the path goes in single quotes, a quote inside it as '\'' (as Omarchy's own loader
  -- does), so a home folder with a space, a quote or a dollar sign still names the file; the arguments follow as they are
  local function shell_quote(text)
    return "'" .. (text:gsub("'", "'\\''")) .. "'"
  end
  local function local_bin(command)
    local name, args = (command or ""):match("^(%S*)(.*)$")
    return shell_quote(HOME .. "/.local/bin/" .. name) .. args
  end

  -- what Omarchy's list of shortcuts (Super + K) runs for a bind: a command, or an expression
  local function bind(keys, press, command, expression)
    if LEFT_ALONE[keys] then return nil end
    if command and o and o.bind_commands then o.bind_commands[press] = command end
    if expression and o and o.bind_expressions then o.bind_expressions[press] = expression end
    hl.unbind(keys)
    return hl.bind(keys, press, { description = TEXT[keys] })
  end

  local function in_phone_window(window)
    return window ~= nil and window.class == "pocketside"
  end
  local function in_phone()
    return in_phone_window(hl.get_active_window())
  end
  local function is_card(window)
    return window ~= nil and window.class == "org.quickshell"
      and (window.title == CARD_TITLE or window.title == CARD_TITLE .. " is back")
  end

  -- down and up apart, as Omarchy sends copy and paste: a chord sent in one go can stay stuck
  local function to_phone(key)
    hl.dispatch(hl.dsp.send_key_state({ mods = "SUPER CTRL", key = key, state = "down" }))
    hl.timer(function()
      hl.dispatch(hl.dsp.send_key_state({ mods = "SUPER CTRL", key = key, state = "up" }))
    end, { timeout = 50, type = "oneshot" })
  end

  -- Omarchy's "Bar panel N": through the shell's own shortcut where it has one, as Omarchy does it
  local direct = {}
  local file = io.open((os.getenv("OMARCHY_PATH") or "/usr/share/omarchy") .. "/default/omarchy/shortcuts", "r")
  if file then
    for line in file:lines() do
      local n = line:match("^panelAt%s+right:(%d+)%s*$")
      if n then direct[tonumber(n)] = true end
    end
    file:close()
  end
  local function bar_panel(n)
    if direct[n] then
      hl.dispatch(hl.dsp.global("omarchy:panelAt.right:" .. n))
    else
      hl.exec_cmd("omarchy-shell -q shell togglePanelAt right " .. n)
    end
  end

  for n = 1, 5 do
    bind("SUPER + CTRL + code:" .. (n + 9), function()
      if in_phone() then to_phone(tostring(n)) else bar_panel(n) end
    end, "omarchy-shell -q shell togglePanelAt right " .. n)
  end

  bind("SUPER + CTRL + LEFT", function()
    if in_phone() then to_phone("Left") else hl.dispatch(hl.dsp.group.prev()) end
  end, nil, "hl.dsp.group.prev()")
  bind("SUPER + CTRL + RIGHT", function()
    if in_phone() then to_phone("Right") else hl.dispatch(hl.dsp.group.next()) end
  end, nil, "hl.dsp.group.next()")

  -- Up and Down exist only for the phone: their bind is on while the phone's window is active
  for keys, key in pairs({ ["SUPER + CTRL + UP"] = "Up", ["SUPER + CTRL + DOWN"] = "Down" }) do
    local handle = bind(keys, function() to_phone(key) end)
    if handle then
      handle:set_enabled(in_phone())
      hl.on("window.active", function(window) handle:set_enabled(in_phone_window(window)) end)
    end
  end

  local toggle = local_bin("pocketside screen toggle")
  bind("SUPER + CTRL + code:19", function()
    if not in_phone() and not is_card(hl.get_active_window()) then
      for _, window in ipairs(hl.get_windows()) do
        if window.class == "pocketside" or is_card(window) then
          hl.dispatch(hl.dsp.focus({ window = "address:" .. window.address }))
          return
        end
      end
    end
    hl.exec_cmd(toggle)
  end, toggle)

  -- from anywhere, not only in the phone's window: a command of ours, plain presses
  for _, row in ipairs(ROWS) do
    local command = local_bin(row.command)
    bind(row.keys, function() hl.exec_cmd(command) end, command)
  end
end
