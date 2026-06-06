# homebase-bts

Browser-tab-sync helper for Homebase.

The JSON file is **desired state**, the browser is **actual state**, and
`homebase-bts` reconciles the two — like a small Kubernetes controller for
your tabs. Full design in [`ARCHITECTURE.md`](ARCHITECTURE.md).

First target: Chrome on macOS. Vivaldi best-effort. More browsers/OSes later.

## How it works

```
schema/      Profile + native-messaging JSON Schema (single source of truth)
cli/         Python CLI + native messaging host (uv)
extension/   MV3 browser extension (WXT + TypeScript)
```

The CLI owns all logic (validation, diff/merge, state, file IO). The extension
only queries/mutates the browser and streams snapshots back — native tab groups
require the extension API.

## Usage

A profile is a JSON file (see [`examples/vacation.json`](examples/vacation.json)):

```json
{
  "schema": 1,
  "id": "vacation",
  "title": "Vacation",
  "browser": { "preferred": "chrome", "strategy": "tab-group" },
  "group": { "title": "Vacation", "color": "cyan", "focus": "first" },
  "tabs": [
    { "url": "https://maps.google.com/" },
    { "url": "https://www.google.com/travel/flights" }
  ],
  "sync": { "mode": "two-way", "delete_missing": false, "adopt_existing": true }
}
```

```bash
homebase-bts apply vacation.json     # reconcile browser to match the file
homebase-bts focus vacation.json     # focus existing group, create nothing
homebase-bts status vacation.json    # diff desired vs actual
homebase-bts export vacation.json    # write browser state back to the file
homebase-bts watch vacation.json     # keep file in sync with the browser

homebase-bts apply .                 # resolve a profile from the folder
homebase-bts doctor                  # check host/extension/permissions
```

Folder mode looks for, in order: `.homebase-bts.json`, `homebase-bts.json`.

Re-running is safe: existing tabs/groups are reused, never duplicated, and other
tabs/windows are untouched. Tabs are never deleted from the file unless
`sync.delete_missing` is `true`.

### Backends

`apply` (and friends) take `--backend`:

- `--backend local` (default): a file-backed **simulator** at
  `~/.config/homebase-bts/sim-browser.json`. No Chrome. Real, idempotent
  reconcile — good for testing the logic and the offline demo.
- `--backend native`: the **real browser** via the extension and the native
  messaging host (see below). Only works while the browser is running.

```text
$ homebase-bts apply examples/vacation.json --backend local   # first run
  tabs:    0 existing, 2 created, 0 moved, 0 removed
$ homebase-bts apply examples/vacation.json --backend local   # idempotent
  tabs:    2 existing, 0 created, 0 moved, 0 removed
```

### Driving the real browser (native messaging)

Architecture: the **host process is owned by the browser** (spawned when the
extension connects) and listens on a unix socket. Ad-hoc CLI commands connect to
that socket — no daemon you maintain. `apply` only works while the browser is up.

`mise run ext:dev` does it all automatically:

```bash
mise run ext:dev    # 1. installs the native host manifest for the dev browser
                    # 2. launches the dev browser with the extension + HMR
mise run cli:run -- apply ../examples/vacation.json --backend native
```

Why it works automatically:
- WXT launches with a **persistent dev profile** at `.dev-profile/` (gitignored),
  not web-ext's throwaway temp profile. The browser resolves the
  native-messaging host dir **relative to its user-data-dir**, so the manifest
  goes into `.dev-profile/NativeMessagingHosts/` — nothing is written to your
  machine's Chrome/Vivaldi dirs at all.
- The unpacked extension ID is **derived from the WXT output path**, so
  `install-dev` computes it (no copying from `chrome://extensions`).

Notes:
- Your daily browser is never touched — dev is fully self-contained under
  `.dev-profile/`. Override the launched binary with `HBTS_DEV_BROWSER_BIN` if you
  want a specific one.
- `native-host install --browser <variant> --extension-id <id>` is the manual,
  machine-level form (for a real, non-dev browser later). `native-host uninstall`
  removes our manifest from machine variant dirs (cleanup). Neither shotguns.
- If the socket is down (`doctor`), the browser launched before the manifest
  existed — restart `mise run ext:dev`.

### Two-way sync

Two-way sync runs **in the host** (which the browser owns) — no separate process
to keep alive. A browser extension can't write arbitrary files (MV3 sandbox), so
the native host does it. `apply` enables it for `two-way` profiles, and it then
keeps the file in sync continuously while the browser is open:

```bash
mise run cli:run -- apply ../tmp/testing.json --backend native
#   ...
#   sync:    two-way enabled (host writes the file while the browser runs)
```

Add/remove/reorder tabs in the group, or rename it / change its colour — each
change (debounced ~1s) is written to the file by the host. By default, closed
browser tabs are kept in the file; set `sync.delete_missing: true` for a 1:1
mirror of the group.

It survives the MV3 service-worker lifecycle: the watch set is persisted in
`storage.session` with top-level event listeners (a change wakes the worker), and
the host persists sync targets to `~/.config/homebase-bts/sync.json` and
re-arms on restart — so sync resumes automatically after the worker/host are
recycled, with no re-`apply`.

`debug` is a read-only viewer (writes nothing) for inspecting what the extension
reports on each change:

```bash
mise run cli:run -- debug ../tmp/testing.json     # prints each snapshot; Ctrl-C to stop
#   snapshot: 3 tabs [https://maps.google.com/, ...]
```

Merge rules:
- Tabs are matched by their **managed URL** (the URL they were opened for), so
  redirects don't pollute the file or create phantom entries.
- New tabs are added in browser order; group title/colour/collapsed sync back.
- Closed tabs are kept unless `sync.delete_missing` is explicitly `true`.
  Atomic write + history under `.homebase-bts/history/`.

Limitations (MVP): navigating an existing managed tab to a *new* site isn't
captured (we pin to the opened URL to survive redirects); the redirect binding
lives in `storage.session` and resets on browser restart, so a redirecting tab
may be re-added once after a restart.

> Status: MVP 1–3. `apply --backend native` (idempotent group + meta + focus),
> `focus` (focus an existing group, create nothing), and continuous two-way sync
> work; `debug` is the read-only viewer. `--dry-run` is `local`-only;
> `status`/`export` follow the plan in [`ARCHITECTURE.md`](ARCHITECTURE.md).
> `doctor` tells you
> which piece is missing.

Config, state, sync targets and logs live under `~/.config/homebase-bts/`.
The host socket is runtime-only: `HBTS_RUNTIME_DIR/homebase-bts/host.sock`,
`$XDG_RUNTIME_DIR/homebase-bts/host.sock`, or the per-user temp fallback.

## Development

Tooling versions and tasks are managed with [mise](https://mise.jdx.dev/).
`mise` provisions Python, Node and uv, and drives all build/dev/test tasks.

```bash
mise install        # provision python/node/uv pinned in mise.toml
mise run setup      # install CLI + extension deps
mise tasks ls       # list all tasks
```

| Task | What it does |
|---|---|
| `mise run setup` | Install everything (`cli:sync` + `ext:install`) |
| `mise run dev` | Extension in Chrome with HMR |
| `mise run build` | Production build |
| `mise run lint` | Ruff + mypy + extension typecheck |
| `mise run test` | All tests |
| `mise run cli:sync` | `uv sync` in `cli/` |
| `mise run cli:run -- <args>` | Run the CLI from the dev venv (no PATH install) |
| `mise run cli:host` | Run the native messaging host from the dev venv |
| `mise run cli:test:watch` | Re-run CLI tests on file change |
| `mise run cli:fmt` | Auto-fix lint + format the CLI |
| `mise run ext:dev` | `npm run dev` in `extension/` |
| `mise run ext:build` | `npm run build` in `extension/` |

The underlying tools work directly too (`cd cli && uv run ...`,
`cd extension && npm run ...`) — `mise` just wraps them with pinned versions and
dependency ordering.

### Loading the extension for development

```bash
mise run ext:dev    # WXT launches Chrome with the dev build + HMR
```

For a manual load: `mise run ext:build`, then in Chrome →
`chrome://extensions` → enable Developer mode → "Load unpacked" →
`extension/.output/chrome-mv3/`. Copy the extension ID into
`homebase-bts native-host install --extension-id <ID>`.

### Wire protocol

`schema/*.json` is authoritative. Its Python mirror is
`cli/src/homebase_bts/protocol.py` and its TS mirror is
`extension/src/protocol.ts`. Change all three in the same commit.

## Testing

```bash
mise run test               # everything
mise run cli:test           # CLI (pytest)
mise run cli:test:watch     # CLI tests, re-run on change
mise run lint               # ruff + mypy + tsc --noEmit
```

### Running the CLI during development

The CLI is **not** installed in `PATH`. `cli:run` executes it from the dev venv
(`cli/.venv`, populated by `uv sync`) via the `project.scripts` entry point.
Pass arguments after `--`:

```bash
mise run cli:run -- --help
mise run cli:run -- apply ../examples/vacation.json
mise run cli:run -- doctor
mise run cli:host                       # native messaging host (stdin/stdout)
```

Direct equivalents (inside `cli/`, same venv, still no PATH install):

```bash
cd cli && uv run homebase-bts apply ../examples/vacation.json
cd cli && uv run pytest -x --tb=short
cd extension && npm run compile
```
