"""Typer CLI. See IDEA.md "CLI commands"."""

from __future__ import annotations

import os
import socket
import uuid
from enum import StrEnum
from pathlib import Path

import typer

from browser_manager import __version__, config, installer, profileio
from browser_manager.backends.local import LocalBackend
from browser_manager.backends.native import HostUnavailable, NativeBackend
from browser_manager.models import Profile, SyncMode
from browser_manager.protocol import ProfileSnapshot, WatchProfile, recv_frame, send_frame
from browser_manager.reconcile import ApplyResult


class BackendName(StrEnum):
    local = "local"
    native = "native"


app = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    help="Manage browser tab-group profiles from files.",
)
native = typer.Typer(help="Native messaging host install/management.")
app.add_typer(native, name="native-host")

ProfileArg = typer.Argument(..., metavar="PROFILE", help="Profile file or a folder to resolve.")
BackendOpt = typer.Option(
    BackendName.local,
    "--backend",
    help="local = file-backed simulator (no browser). native = real browser via extension.",
)
ExtensionIdOpt = typer.Option(..., help="Extension ID allowed to connect.")
BrowserOpt = typer.Option(
    ..., "--browser", help="Single browser variant to install into (e.g. chromium)."
)
ExtensionDirOpt = typer.Option(
    ..., "--extension-dir", help="WXT chrome output dir; its absolute path determines the ID."
)
ManifestDirOpt = typer.Option(
    ...,
    "--manifest-dir",
    help="NativeMessagingHosts dir to write into (the dev profile's, not a machine variant).",
)


def _run_apply(profile: str, backend: BackendName, dry_run: bool) -> None:
    path = profileio.resolve(profile)
    prof: Profile = profileio.load(path)
    impl: LocalBackend | NativeBackend = (
        NativeBackend(config.host_sock())
        if backend is BackendName.native
        else LocalBackend(config.sim_store())
    )
    try:
        result: ApplyResult = impl.apply(prof, dry_run=dry_run)
        typer.echo(result.render(prof.title or prof.id, source=path))
        if not dry_run and isinstance(impl, NativeBackend) and prof.sync.mode is SyncMode.two_way:
            impl.enable_sync(prof.id, str(path.resolve()), _group_title(prof))
            typer.echo("  sync:    two-way enabled (host writes the file while the browser runs)")
    except HostUnavailable as exc:
        raise typer.BadParameter(str(exc)) from exc


def _group_title(prof: Profile) -> str:
    return prof.group.title or prof.title or prof.id


def _not_implemented(command: str) -> None:
    typer.echo(f"{command} is not implemented in this MVP", err=True)
    raise typer.Exit(code=2)


@app.command()
def apply(
    profile: str = ProfileArg,
    backend: BackendName = BackendOpt,
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Print the plan without changing browser state."
    ),
) -> None:
    """Reconcile the browser to match the profile (idempotent).

    Executes by default. Re-running is safe and reuses existing tabs.
    """
    _run_apply(profile, backend, dry_run)


@app.command()
def focus(profile: str = ProfileArg) -> None:
    """Focus an existing profile/group/window without creating missing tabs."""
    prof = profileio.load(profileio.resolve(profile))
    impl = NativeBackend(config.host_sock())
    try:
        result = impl.focus(prof)
    except HostUnavailable as exc:
        raise typer.BadParameter(str(exc)) from exc
    state = "focused" if result.focused else "not focused"
    typer.echo(
        "\n".join(
            [
                prof.title or prof.id,
                f"  browser: {prof.browser.preferred.value}",
                f"  group:   {_group_title(prof)}",
                f"  focus:   {state} ({prof.group.focus})",
            ]
        )
    )


@app.command()
def export(profile: str = ProfileArg) -> None:
    """Snapshot actual browser state back into the file (atomic write)."""
    profileio.resolve(profile)
    _not_implemented("export")


@app.command()
def status(profile: str = ProfileArg) -> None:
    """Show diff between desired and actual state."""
    profileio.load(profileio.resolve(profile))
    _not_implemented("status")


@app.command()
def debug(profile: str = ProfileArg) -> None:
    """Read-only: print live group snapshots for a profile (writes nothing).

    Two-way sync is enabled by `apply` and runs in the host; this just lets you
    watch what the extension reports on each change. Ctrl-C to stop.
    """
    path = profileio.resolve(profile)
    prof = profileio.load(path)

    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.connect(str(config.host_sock()))
    except (FileNotFoundError, ConnectionRefusedError) as exc:
        raise typer.BadParameter(
            "native host not reachable — is the browser running? run `browser-manager doctor`"
        ) from exc

    typer.echo(f"debug {prof.id!r} (group {_group_title(prof)!r}); Ctrl-C to stop")
    with sock:
        send_frame(
            sock,
            WatchProfile(
                request_id=str(uuid.uuid4()),
                profile_id=prof.id,
                group_title=_group_title(prof),
                debug=True,
            ),
        )
        try:
            while True:
                msg = recv_frame(sock)
                if msg is None:
                    typer.echo("host closed the connection")
                    break
                if isinstance(msg, ProfileSnapshot):
                    urls = ", ".join(t.url for t in msg.tabs)
                    typer.echo(f"snapshot: {len(msg.tabs)} tabs [{urls}]")
        except KeyboardInterrupt:
            typer.echo("\nstopped")


@app.command()
def doctor() -> None:
    """Check native host install, extension origin, and live socket."""
    ok = True
    for check in installer.doctor():
        mark = "ok " if check.ok else "FAIL"
        ok = ok and check.ok
        typer.echo(f"[{mark}] {check.name}: {check.detail}")
    if not ok:
        raise typer.Exit(code=1)


@native.command("install")
def native_install(
    extension_id: str = ExtensionIdOpt,
    browser: installer.Browser = BrowserOpt,
) -> None:
    """Write the native messaging manifest into one browser variant."""
    path = installer.install_native_host(extension_id, browser=browser)
    typer.echo(f"wrote {path}")


@native.command("install-dev")
def native_install_dev(
    extension_dir: str = ExtensionDirOpt,
    manifest_dir: str = ManifestDirOpt,
) -> None:
    """Install the manifest into the dev profile, computing the extension ID itself."""
    ext_id = installer.extension_id_for_path(Path(os.path.abspath(extension_dir)))
    path = installer.install_native_host(ext_id, directory=Path(os.path.abspath(manifest_dir)))
    typer.echo(f"dev extension id: {ext_id}")
    typer.echo(f"wrote {path}")


@native.command("uninstall")
def native_uninstall() -> None:
    """Remove the native messaging manifest."""
    for path in installer.uninstall_native_host():
        typer.echo(f"removed {path}")


@app.command()
def version() -> None:
    typer.echo(__version__)
