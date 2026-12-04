#!/usr/bin/env python3
"""Build this mod from Herdr's shipped `sheet-side` mod (the sidebar) plus a "Waiting" state in its
Agents list.

Herdr replaces its shipped mods on every start and never updates copies, so this mod is derived,
not copied: sync.py runs this on every start (see layout.json). The layout shows this mod only
where `sheet-side` shows the agents part. Each edit below must match the shipped file exactly
once; if one doesn't (Herdr changed that code), nothing is written and the exit code is
non-zero, and sync.py leaves Herdr's own list in the layout.
"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHIPPED = HERE.parent / "sheet-side"

EDITS = {"agents.js": [
    # exec and appHome, to run holding.py
    ('import { agents, terminals,', 'import { exec, appHome, agents, terminals,'),
    # the new state sorts between Working and Idle
    ('const rank = { blocked: 4, done: 3, working: 2, idle: 1 };',
     'const rank = { blocked: 4, done: 3, working: 2, waiting: 1.5, idle: 1 };\n'
     '// "1 shell, schedule 17 9 * * *" -> "1 shell +1"\n'
     'const brief = why => {\n'
     '  const parts = why.split(", ");\n'
     '  return parts[0].split(" ").slice(0, parts[0].startsWith("schedule") ? 1 : 2).join(" ") + (parts.length > 1 ? ` +${parts.length - 1}` : "");\n'
     '};'),
    ('const sections = { blocked: "Needs you", done: "Done", working: "Working", idle: "Idle" };',
     'const sections = { blocked: "Needs you", done: "Done", working: "Working", waiting: "Waiting", idle: "Idle" };'),
    # its mark: a clock, in the done color while it has news you haven't seen
    ('function mark(t, status, compact = false) {\n',
     'function mark(t, status, compact = false, unseen = false) {\n'
     '  if (status === "waiting") return h_flex().w(14).flex_none().items_center().justify_center()\n'
     '    .child(svg("mods/workspace-chrome/clock.svg").size(12).text_color(unseen ? t.done : t.muted));\n'),
    # ask holding.py every 15 seconds which agents still hold background work
    ('    if (persist) cx.timer.every(30000, cx => { if (window()?.visible && agents().length) cx.notify(); });\n',
     '    if (persist) cx.timer.every(30000, cx => { if (window()?.visible && agents().length) cx.notify(); });\n'
     '    this.holding = {};\n'
     '    if (!persist) return;\n'
     '    const poll = cx => cx.spawn(async cx => {\n'
     '      try {\n'
     '        const r = await exec("python3", [`${appHome()}/mods/agents-holding/holding.py`], { timeout: 30000 });\n'
     '        if (r.code === 0) { this.holding = JSON.parse(r.stdout); cx.notify(); }\n'
     '        else console.log(`agents-holding: ${r.stderr.trim()}`);\n'
     '      } catch (e) { console.log(`agents-holding: ${e}`); }\n'
     '    });\n'
     '    cx.timer.every(15000, poll);\n'
     '    poll(cx);\n'
     '    // Herdr replaced its shipped mods on start: rebuild this one from them, and the layout.\n'
     '    cx.spawn(async () => {\n'
     '      try { await exec("python3", [`${appHome()}/mods/agents-holding/sync.py`]); } catch (e) { console.log(`agents-holding: ${e}`); }\n'
     '    });\n'),
    # waiting is not the agent finishing: keep the time it stopped
    ('      const status = a.status === "done" ? "idle" : a.status;\n',
     '      const status = a.status === "done" || a.status === "waiting" ? "idle" : a.status;\n'),
    # turn over but still holding something: waiting. Claude reports "working" while a background
    # shell or task runs; holding.py only lists those whose turn has ended.
    ('    const list = agents().map(agent => {\n',
     '    const list = agents().map(agent => (this.holding?.[agent.address] && ["idle", "done", "working"].includes(agent.status)\n'
     '      ? { ...agent, status: "waiting", unseen: agent.status === "done", why: this.holding[agent.address] } : agent)).map(agent => {\n'),
    # the row says what it waits on, in place of how long ago it stopped
    ('      .when(this.hovered !== a.address, el => el.child(div().flex_none().text_size(11.5).text_color(t.dim).child(duration)))\n'
     '      .child(mark(t, a.status, byPriority && !a.pinned));\n',
     '      .when(this.hovered !== a.address, el => el.child(div().id(`why-${a.address}`).flex_none().text_size(11.5).text_color(t.dim)\n'
     '        .when(Boolean(a.why), el => el.tooltip(`Still holding: ${a.why} (stopped ${duration} ago)`))\n'
     '        .child(a.why ? brief(a.why) : duration)))\n'
     '      .child(mark(t, a.status, byPriority && !a.pinned, a.unseen));\n'),
]}


def write(path, text):
    if path.exists() and path.read_text() == text:
        return False
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text)
    os.replace(tmp, path)
    return True


def main():
    try:
        files = {p.name: p.read_text() for p in SHIPPED.iterdir() if p.suffix == ".js" or p.name == "mod.json"}
    except OSError:
        sys.exit("agents-holding: Herdr's own sheet-side mod isn't there yet (start Herdr once), skipped")
    for name, edits in EDITS.items():
        src = files.get(name, "")
        for old, new in edits:
            if src.count(old) != 1:
                sys.exit(f"agents-holding: Herdr's sheet-side mod changed, this edit no longer fits: {name}: {old.strip()[:70]}")
            src = src.replace(old, new)
        files[name] = src
    changed = False
    for name, text in files.items():
        if name.endswith(".js"):
            text = "// GENERATED by patch.py from mods/sheet-side: edit patch.py, not this file.\n" + text
        changed = write(HERE / name, text) or changed
    if changed:
        print("updated mods/agents-holding")


if __name__ == "__main__":
    main()
