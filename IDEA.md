# Browser Manager — CLI + Browser Extension

## Goal

Build a system that lets the user define browser profiles in files and apply them idempotently.

Example commands:

```bash

browser-manager vacation.json

browser-manager .

browser-manager apply vacation.json

browser-manager focus vacation.json

browser-manager export vacation.json

browser-manager watch vacation.json

```

The system must be idempotent:

- If tabs/group do not exist: create them.

- If they already exist: do not create duplicates.

- If the command is run again: focus the existing profile/group.

- If the browser group is changed manually: allow writing those changes back to the JSON file.

- Other browser tabs, windows and tab groups must not be affected.

- First stable target: Chrome on macOS.

- Vivaldi should be supported best-effort.

- Architecture must allow additional browsers and operating systems later.

## Main conclusion

The project should be split into two parts:

1. Python CLI/native host

2. Browser extension

Full native Chrome tab group support requires the browser extension API.

Without an extension, it is possible to control tabs/windows on macOS using AppleScript/JXA/chrome-cli-like automation, but not to robustly control native tab groups, group title, color, collapsed state or group membership.

## Technology choices

### CLI

- Python 3.11+

- Typer, Click or argparse for CLI

- Pydantic for config/schema validation

- SQLite for local state

- Atomic file writes

- Native Messaging host for Chrome/Vivaldi extension

- Optional macOS fallback backend via AppleScript/JXA/chrome-cli

### Extension

- Manifest V3

- JavaScript or TypeScript

- Chrome APIs:

  - chrome.tabs

  - chrome.tabGroups

  - chrome.windows

  - chrome.runtime

  - chrome.storage

  - chrome.nativeMessaging

Required extension permissions:

```json

{

  "permissions": [

    "tabs",

    "tabGroups",

    "nativeMessaging",

    "storage"

  ]

}

```

## Browser API findings

Chrome has an official `chrome.tabGroups` API for native tab groups.

It supports:

- query tab groups

- update group title

- update group color

- update collapsed state

The `chrome.tabs` API is used for:

- query tabs

- create tabs

- update/focus tabs

- group/ungroup tabs

- move/reorder tabs

Important: Chrome tab group IDs are only stable within one browser session. Do not store `groupId` as a permanent identity by itself.

Therefore the system needs local state plus fallback matching.

## Vivaldi findings

Vivaldi is Chromium-based and supports many Chrome extensions.

However, Vivaldi Tab Stacks are not necessarily the same thing as Chrome native Tab Groups.

Therefore:

- Chrome backend: native tab groups

- Vivaldi backend: best-effort

- Vivaldi fallback: one-window-per-profile strategy

Do not design the system so that Vivaldi requires perfect Chrome-tabGroups semantics from day one.

## Do not use Chrome DevTools Protocol as the primary solution

CDP can control Chrome, but should not be the primary engine.

Reasons:

- Requires remote debugging.

- Newer Chrome versions restrict remote debugging against the default user data dir.

- Weaker security model for normal desktop usage.

- Better suited for testing/automation than normal daily browser usage.

- Native tab group metadata is better handled through the extension API.

CDP can be added later as a testing/fallback backend.

## Existing projects investigated

### Tab Session Manager

Useful for:

- session save/restore

- cross-browser support

- auto-save

- import/export

- tab groups in some browsers

Missing for this project:

- file as desired state

- CLI idempotency

- per-folder/project workflow

- live reconciliation against native tab group

### Session Buddy

Useful for:

- manual session management

- export

- dashboard

Missing:

- CLI

- desired state reconciliation

- native file-backed profile workflow

### OneTab

Useful for:

- simple URL list

- import/export

Missing:

- native tab groups

- idempotent apply

- live sync

### chrome-tab-group-exporter

Useful inspiration for:

- export/import of Chrome tab groups as JSON

Missing:

- appears small/simple

- not robust enough as project foundation

- not a full controller/sync model

### GoogleChromeLabs browser-tab-session-manager

Conceptually interesting, but not a complete solution for this use case.

### Alfred Browser Tabs / chrome-cli

Relevant for extension-free macOS backend.

Can usually:

- list tabs

- search tabs

- focus tabs

- open tabs

- support workflows around Chrome/Vivaldi/Brave/Edge/Arc/Safari

Cannot robustly:

- create native Chrome tab groups

- read/write group title/color/collapsed

- control group membership fully

## Mental model

Build the system as a small Kubernetes-style controller:

```text

desired state: JSON file

actual state: browser tabs/groups

controller: browser-manager

reconcile: make browser match file

watch: make file reflect browser changes

```

## File format

Example:

```json

{

  "schema": 1,

  "id": "vacation",

  "title": "Vacation",

  "browser": {

    "preferred": "chrome",

    "strategy": "tab-group",

    "window": "current"

  },

  "group": {

    "title": "Vacation",

    "color": "cyan",

    "collapsed": false,

    "focus": "first"

  },

  "tabs": [

    {

      "id": "maps",

      "url": "https://maps.google.com/",

      "title": "Maps",

      "pinned": false

    },

    {

      "id": "flights",

      "url": "https://www.google.com/travel/flights",

      "title": "Flights",

      "pinned": false

    }

  ],

  "sync": {

    "mode": "two-way",

    "delete_missing": false,

    "adopt_existing": true,

    "match": "normalized-url"

  }

}

```

## Important fields

| Field | Meaning |

|---|---|

| schema | Schema version |

| id | Stable profile ID |

| title | Human-readable profile title |

| browser.preferred | chrome, vivaldi, brave, edge, firefox |

| browser.strategy | tab-group, window |

| group.title | Native tab group title |

| group.color | Chrome group color |

| group.collapsed | Whether the group should be collapsed |

| group.focus | first, last-active, specific tab id |

| tabs[].id | Stable tab identity |

| tabs[].url | URL |

| tabs[].title | Optional expected title |

| tabs[].pinned | Whether the tab should be pinned |

| sync.mode | apply-only, two-way, manual |

| sync.delete_missing | Whether closed tabs are removed from file |

| sync.adopt_existing | Whether existing tabs outside the group can be moved in |

| sync.match | exact-url, normalized-url, id, title-url |

## Safe defaults

```json

{

  "sync": {

    "mode": "two-way",

    "delete_missing": false,

    "adopt_existing": true,

    "match": "normalized-url"

  }

}

```

Do not delete tabs from the file automatically by default.

## URL normalization

Implement URL normalization for matching.

Should be able to remove:

- utm_source

- utm_medium

- utm_campaign

- fbclid

- gclid

- common tracking query parameters

Should allow configuring whether URL hash/fragments are kept.

Example:

```text

https://example.com/page?utm_source=x

=> https://example.com/page

```

For GitHub, hashes can be important, so this should be policy-driven.

## CLI commands

### apply

```bash

browser-manager apply vacation.json

```

Read file and reconcile browser state.

### focus

```bash

browser-manager focus vacation.json

```

Focus existing profile/group/window. Do not create missing tabs unless configured.

### export

```bash

browser-manager export vacation.json

```

Read actual browser state and write snapshot back to file.

### watch

```bash

browser-manager watch vacation.json

```

Keep a process running, observe browser changes via extension/native messaging and write them back to file.

### status

```bash

browser-manager status vacation.json

```

Show diff between desired and actual state.

### doctor

```bash

browser-manager doctor

```

Check:

- native host installed

- extension installed

- browser available

- permissions

- native messaging works

- config/state paths

## Folder resolver

If the argument is a folder:

```bash

browser-manager .

```

Search for:

```text

.browser-tabs.json

browser-tabs.json

.browser-manager.json

```

Priority should be in that order.

## Reconcile algorithm

When the user runs:

```bash

browser-manager vacation.json

```

Do:

1. Parse and validate JSON.

2. Find target browser.

3. Start browser if needed.

4. Contact extension via Native Messaging.

5. Query actual browser state:

   - windows

   - tabs

   - groups

6. Find existing managed group:

   - first via local state: profile id -> browser/group/window

   - fallback via group title

   - fallback via most matching tabs

7. If not found:

   - create group

8. For every desired tab:

   - check whether a match exists in the group

   - if yes: keep it

   - if it exists outside the group and adopt_existing=true: move it into the group

   - otherwise: create a new tab

9. Reorder tabs according to config.

10. Set pinned state if supported.

11. Set group title/color/collapsed.

12. Focus target tab.

13. Focus window.

14. Update local state.

15. Return clear status.

Example output:

```text

Vacation

  browser: Google Chrome

  group: existing

  tabs: 6 existing, 1 created, 0 removed, 2 moved

  focus: Flights

  file: unchanged

```

## Focus logic

Focus should do:

1. Find group.

2. Find target tab:

   - `group.focus` specific tab id

   - otherwise last active tab from state

   - otherwise first tab in group

3. Expand group if `collapsed=false`.

4. Activate tab.

5. Focus window.

Chrome API calls conceptually:

```text

chrome.tabGroups.update(groupId, { collapsed: false })

chrome.tabs.update(tabId, { active: true })

chrome.windows.update(windowId, { focused: true })

```

## Conflict policy

| Situation | Default handling |

|---|---|

| Tab exists in group | Keep |

| Tab exists outside group | Move in if adopt_existing=true |

| Tab exists in another window | Move if adopt_existing=true |

| Extra tab in group | Write to file if two-way |

| URL changed | Update tab entry if tab id is known |

| Tab closed | Do not remove from file if delete_missing=false |

| Group with same name exists multiple places | Pick group with most matching tabs |

| Ambiguous match | Return warning, do not act destructively |

| Browser not running | Start browser |

| Extension not responding | Error with suggestion to run doctor/install |

## Two-way sync

Extension observes browser events:

```text

chrome.tabs.onCreated

chrome.tabs.onUpdated

chrome.tabs.onRemoved

chrome.tabs.onMoved

chrome.tabs.onAttached

chrome.tabs.onDetached

chrome.tabGroups.onUpdated

```

On change:

1. Debounce, e.g. 1000 ms.

2. Snapshot managed group.

3. Send snapshot to Python native host.

4. Python reads existing JSON.

5. Merge actual state into file state.

6. Atomic write.

7. Create backup/history.

Do not write on every single browser event without debounce.

## Atomic writes

When updating files:

1. Read existing file.

2. Preserve formatting as well as practical.

3. Write new file to temp.

4. fsync temp.

5. rename temp over original.

6. Optionally fsync parent directory.

7. Create backup/history.

Example paths:

```text

vacation.json

.browser-manager/history/vacation.2026-06-03T12-30-00.json

```

## Local state

Use SQLite.

Example tables:

```sql

profiles(

  profile_id text primary key,

  file_path text not null,

  browser text not null,

  strategy text not null,

  last_seen text,

  last_hash text

);

bindings(

  profile_id text not null,

  browser text not null,

  browser_profile text,

  window_id integer,

  group_id integer,

  last_seen text,

  confidence text,

  primary key(profile_id, browser, browser_profile)

);

tabs(

  profile_id text not null,

  tab_id text not null,

  url text not null,

  normalized_url text,

  last_browser_tab_id integer,

  last_seen text,

  primary key(profile_id, tab_id)

);

```

Do not trust group_id/window_id as permanent identity.

## Native Messaging

Extension communicates with Python native host.

Message examples:

```json

{

  "type": "ensure_profile",

  "request_id": "uuid",

  "profile": {

    "id": "vacation",

    "title": "Vacation",

    "group": {

      "title": "Vacation",

      "color": "cyan"

    },

    "tabs": []

  }

}

```

```json

{

  "type": "profile_snapshot",

  "request_id": "uuid",

  "profile_id": "vacation",

  "browser": "chrome",

  "window_id": 3,

  "group_id": 17,

  "tabs": [

    {

      "browser_tab_id": 123,

      "url": "https://maps.google.com/",

      "title": "Maps",

      "pinned": false,

      "active": true,

      "index": 0

    }

  ]

}

```

```json

{

  "type": "ensure_result",

  "request_id": "uuid",

  "ok": true,

  "created_tabs": 1,

  "existing_tabs": 6,

  "moved_tabs": 2,

  "focused": true

}

```

## Extension responsibilities

Extension should:

- Receive ensure/focus/snapshot requests.

- Query tabs/groups/windows.

- Create tabs.

- Move tabs.

- Group tabs.

- Update group title/color/collapsed.

- Focus window/tab.

- Observe changes in managed groups.

- Send snapshot to native host.

- Not write files itself.

- Not own more complex business logic than necessary.

## CLI responsibilities

CLI should:

- Parse config.

- Validate schema.

- Manage state DB.

- Handle file IO.

- Handle diff/merge policy.

- Talk to native host/extension.

- Install native host manifest.

- Provide good status/diagnostics.

- Be browser/backend-agnostic.

## macOS extension-free fallback

Implement later as a macOS backend without extension.

Backend name:

```text

macos-automation

```

Possible technologies:

- AppleScript

- JXA

- chrome-cli

Supports:

- open tabs

- find existing tabs

- focus tabs

- list windows/tabs

- one-window-per-profile

Does not robustly support:

- native Chrome tab groups

- group title/color/collapsed

- group membership

Fallback strategy:

```json

{

  "browser": {

    "preferred": "vivaldi",

    "strategy": "window"

  }

}

```

Then profile means dedicated browser window.

## Browser strategies

### tab-group

Primary for Chrome.

```json

{

  "browser": {

    "strategy": "tab-group"

  }

}

```

Use native tab group.

### window

Fallback for Vivaldi/macOS automation.

```json

{

  "browser": {

    "strategy": "window"

  }

}

```

Profile is represented by a dedicated window.

An anchor tab may be used:

```text

browser-manager://profile/vacation

```

or a local file/dashboard tab.

## Security

Extension permissions are sensitive.

The `tabs` permission can read URL/title for browser tabs.

Mitigations:

- Keep extension local/open-source.

- Native host should only accept the expected extension ID.

- Do not expose unauthenticated localhost APIs by default.

- Do not log full URLs with tokens unless debug is enabled.

- Redact known sensitive query params.

- Atomic writes.

- Backup/history.

- Least privilege as far as practical.

- Clear install warning.

## Logging

Log to:

```text

~/.config/browser-manager/logs/browser-manager.log

```

Do not log sensitive URLs by default.

Example safe log:

```text

profile=vacation action=ensure created=1 existing=6 moved=2 focused=true

```

Debug can be enabled explicitly.

## Config paths

Linux/macOS:

```text

~/.config/browser-manager/config.toml

~/.config/browser-manager/state.sqlite

~/.config/browser-manager/logs/

```

macOS native messaging manifest path for Chrome should be handled by installer/doctor.

## Installer

CLI should have:

```bash

browser-manager install-native-host

browser-manager uninstall-native-host

browser-manager doctor

```

Installer must:

- write native messaging manifest

- point manifest to Python executable/entrypoint

- show extension ID that must match

- validate that host can start

## MVP plan

### MVP 1

Chrome + extension + CLI.

Features:

- `browser-manager apply vacation.json`

- create/focus native tab group

- create missing tabs

- avoid duplicates

- set group title/color

- focus group/tab/window

No writeback yet.

### MVP 2

Add:

- `browser-manager status`

- diff desired vs actual

- manual `export`

### MVP 3

Add:

- `watch`

- extension event observation

- debounced snapshots

- atomic file writeback

- backups/history

### MVP 4

Add:

- folder mode

- `.browser-tabs.json`

- better URL normalization

- conflict handling

### MVP 5

Add:

- Vivaldi window strategy

- macOS automation fallback

- optional chrome-cli backend

### MVP 6

Add:

- Brave/Edge support

- Firefox investigation

- importers from Tab Session Manager/OneTab/Session Buddy if useful

## Non-goals for first version

Do not implement first:

- full Safari support

- CDP backend as primary

- cloud sync

- GUI

- complex tab tree/workspace management

- destructive delete behavior

- perfect Vivaldi Tab Stack integration

## Expected UX

Create file:

```json

{

  "schema": 1,

  "id": "vacation",

  "title": "Vacation",

  "browser": {

    "preferred": "chrome",

    "strategy": "tab-group"

  },

  "group": {

    "title": "Vacation",

    "color": "cyan",

    "collapsed": false,

    "focus": "first"

  },

  "tabs": [

    {

      "id": "maps",

      "url": "https://maps.google.com/"

    },

    {

      "id": "flights",

      "url": "https://www.google.com/travel/flights"

    }

  ],

  "sync": {

    "mode": "two-way",

    "delete_missing": false,

    "adopt_existing": true,

    "match": "normalized-url"

  }

}

```

Run:

```bash

browser-manager vacation.json

```

Expected:

- Browser opens if needed.

- Tab group `Vacation` exists.

- Desired tabs exist inside group.

- Existing tabs are reused.

- Group is focused.

- Re-running command only focuses/reconciles.

- No duplicate tabs.

## Key design principle

The JSON file is desired state.

The browser is actual state.

The CLI + extension reconcile the two.

"""

path = Path("/mnt/data/browser-manager-project-spec.md")

path.write_text(content, encoding="utf-8")

print(str(path))