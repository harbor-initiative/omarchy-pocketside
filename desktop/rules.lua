-- SPDX-License-Identifier: LicenseRef-MITNC-1.1
-- Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
-- The phone's windows and the keyboard they take. Every part runs on its own: a part that this Omarchy version lacks,
-- or that fails, is left out and named in the log, and the others go on.

local PHONE = { "pocketside", "pocketside-app" }
local CARD_TITLE = "Pocketside lock"                  -- the lock card; " is back" behind it when it came by itself

local function run_part(name, part)
  local ok, err = pcall(part)
  if not ok then
    io.stderr:write("pocketside: ", name, " left out: ", tostring(err), "\n")
  end
end

-- Where a window first opens: about the place and the size the service then sets exactly.
local function first_look()
  return {
    float = true,
    pin = true,
    size = { "monitor_h*0.416", "monitor_h*0.9" },
    move = { "monitor_w-monitor_h*0.416-8", "monitor_h*0.04" },
    rounding = 12,
    border_size = 1,
    animation = "slide right",
  }
end

local function windows()
  if not (o and o.window) then return end
  for _, class in ipairs(PHONE) do
    o.window({ class = "^" .. class .. "$" }, first_look())
  end
  o.window({ class = "^org\\.quickshell$", title = "^" .. CARD_TITLE .. "( is back)?$" }, first_look())
  if hl and hl.plugin and hl.plugin.hyprbars and hl.window_rule then
    for _, class in ipairs(PHONE) do
      hl.window_rule({ match = { class = "^" .. class .. "$" }, ["hyprbars:no_bar"] = true })
    end
  end
end

-- A window that comes by itself (its title ends in " is back") must not take the keyboard from somebody who types in
-- another program. It gets the keyboard only when the window whose place it takes has it. A window the person asked
-- for with a click gets the keyboard like any other. The rules are switched as the keyboard moves, not focused: a
-- focus call would also throw the mouse pointer into the window.
local function keyboard()
  if not (hl and hl.on and hl.window_rule and hl.get_windows and hl.get_active_window and hl.timer) then return end
  if not (hl.dsp and hl.dsp.focus and hl.dsp.window and hl.dsp.window.resize and hl.dsp.window.move) then return end

  local function kind(window)
    if window == nil then return nil end
    if window.class == "pocketside" or window.class == "pocketside-app" then return "phone" end
    if window.class == "org.quickshell" and (window.title == CARD_TITLE or window.title == CARD_TITLE .. " is back") then
      return "card"
    end
  end

  local quiet = {
    hl.window_rule({ match = { class = "^pocketside$", title = "^.+ is back$" }, no_initial_focus = true }),
    hl.window_rule({ match = { class = "^pocketside-app$", title = "^.+ is back$" }, no_initial_focus = true }),
    hl.window_rule({ match = { class = "^org\\.quickshell$", title = "^" .. CARD_TITLE .. " is back$" },
                     no_initial_focus = true }),
  }

  local function other_of(window)               -- the card for the picture, the picture for the card, while it is there
    local new = kind(window)
    for _, other in ipairs(hl.get_windows()) do
      local old = kind(other)
      if old and new and old ~= new then return other end
    end
  end

  -- A window that comes back by itself takes no keys, while anything else holds them. The one exception is a window
  -- that had the keys when it closed: `held` is that window's mark, and only the next one of ours gets the keys.
  local on, held = true, nil
  local function follow()
    local want = held == nil
    if want ~= on then
      on = want
      for _, rule in ipairs(quiet) do rule:set_enabled(want) end
    end
  end
  hl.on("window.active", follow)
  follow()

  hl.on("window.close", function(window)
    local active = hl.get_active_window()
    if not (kind(window) and active and active.address == window.address) then return end
    if other_of(window) then
      -- it went while it had the keyboard, and the other one stands there: that one has it now
      hl.timer(function()
        local other = kind(hl.get_active_window()) == nil and other_of(window)
        if other then hl.dispatch(hl.dsp.focus({ window = other })) end
      end, { timeout = 30, type = "oneshot" })
      return
    end
    -- it may be back in a moment: the next one, and only that, gets the keyboard again
    local mine = {}
    held = mine
    follow()
    hl.timer(function()
      if held == mine then
        held = nil
        follow()
      end
    end, { timeout = 5000, type = "oneshot" })
  end)

  hl.on("window.open", function(window)
    held = nil                  -- any window that opens now ends a hold: the keys go with the new window
    follow()
    if not kind(window) then return end
    local other = other_of(window)
    if other then
      local selector = "address:" .. window.address
      hl.dispatch(hl.dsp.window.resize({ x = other.size.x, y = other.size.y, window = selector }))
      hl.dispatch(hl.dsp.window.move({ x = other.at.x, y = other.at.y, window = selector }))
    end
  end)
end
