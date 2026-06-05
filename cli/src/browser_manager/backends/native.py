"""Native backend: talks to the Chrome-owned host over a unix socket.

The host (browser-manager-host) is spawned by Chrome when the extension
connects, and listens on config.host_sock(). This backend sends one request,
reads one reply, and exits — fully ad-hoc, no daemon to maintain.
"""

from __future__ import annotations

import socket
import uuid
from pathlib import Path

from browser_manager.models import Profile
from browser_manager.protocol import (
    EnsureProfile,
    EnsureResult,
    FocusProfile,
    Message,
    WatchProfile,
    recv_frame,
    send_frame,
)
from browser_manager.reconcile import ApplyResult


class HostUnavailable(RuntimeError):
    pass


class NativeBackend:
    name = "native"

    def __init__(self, sock_path: Path) -> None:
        self.sock_path = str(sock_path)

    def available(self) -> bool:
        return Path(self.sock_path).exists()

    def _connect(self) -> socket.socket:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.connect(self.sock_path)
        except (FileNotFoundError, ConnectionRefusedError) as exc:
            raise HostUnavailable(
                "native host not reachable — is the browser running with the "
                "extension loaded? run `browser-manager doctor`"
            ) from exc
        return sock

    def enable_sync(self, profile_id: str, file_path: str, group_title: str) -> None:
        """Register persistent host-side two-way sync."""
        sock = self._connect()
        with sock:
            send_frame(
                sock,
                WatchProfile(
                    request_id=str(uuid.uuid4()),
                    profile_id=profile_id,
                    group_title=group_title,
                    file_path=file_path,
                ),
            )
            reply = recv_frame(sock)
        if reply is None:
            raise HostUnavailable("native host closed the connection unexpectedly")
        if not isinstance(reply, EnsureResult):
            raise HostUnavailable(f"unexpected reply from host: {reply.type}")
        if not reply.ok:
            raise HostUnavailable(reply.error or "sync registration failed")

    def _roundtrip(self, msg: Message) -> Message:
        sock = self._connect()
        with sock:
            send_frame(sock, msg)
            reply = recv_frame(sock)
        if reply is None:
            raise HostUnavailable("native host closed the connection unexpectedly")
        return reply

    def focus(self, profile: Profile) -> EnsureResult:
        reply = self._roundtrip(
            FocusProfile(
                request_id=str(uuid.uuid4()),
                profile_id=profile.id,
                group_title=profile.group.title or profile.title or profile.id,
                focus=profile.group.focus,
            )
        )
        if not isinstance(reply, EnsureResult):
            raise HostUnavailable(f"unexpected reply from host: {reply.type}")
        if not reply.ok:
            raise HostUnavailable(reply.error or "focus failed")
        return reply

    def apply(self, profile: Profile, *, dry_run: bool) -> ApplyResult:
        if dry_run:
            raise HostUnavailable(
                "--dry-run is not supported with --backend native yet; use --backend local"
            )
        reply = self._roundtrip(EnsureProfile(request_id=str(uuid.uuid4()), profile=profile))
        if not isinstance(reply, EnsureResult):
            raise HostUnavailable(f"unexpected reply from host: {reply.type}")
        if not reply.ok:
            raise HostUnavailable(reply.error or "ensure failed")
        return ApplyResult(
            browser=profile.browser.preferred.value,
            group="new" if reply.group_created else "existing",
            group_title=profile.group.title or profile.title or profile.id,
            created=reply.created_tabs,
            existing=reply.existing_tabs,
            moved=reply.moved_tabs,
            removed=reply.removed_tabs,
            focus=profile.group.focus,
            applied=True,
        )
