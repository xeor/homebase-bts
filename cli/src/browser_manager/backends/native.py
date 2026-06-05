"""Native backend: talks to the Chrome-owned host over a unix socket.

The host (browser-manager-host) is spawned by Chrome when the extension
connects, and listens on config.host_sock(). This backend sends one request,
reads one reply, and exits — fully ad-hoc, no daemon to maintain.
"""

from __future__ import annotations

import socket
import struct
import uuid
from pathlib import Path

from browser_manager.models import Profile
from browser_manager.protocol import (
    EnsureProfile,
    EnsureResult,
    Message,
    decode_frame,
    encode_frame,
)
from browser_manager.reconcile import ApplyResult


class HostUnavailable(RuntimeError):
    pass


def _recv_exactly(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise HostUnavailable("native host closed the connection unexpectedly")
        buf.extend(chunk)
    return bytes(buf)


class NativeBackend:
    name = "native"

    def __init__(self, sock_path: Path) -> None:
        self.sock_path = str(sock_path)

    def available(self) -> bool:
        return Path(self.sock_path).exists()

    def _roundtrip(self, msg: Message) -> Message:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.connect(self.sock_path)
        except (FileNotFoundError, ConnectionRefusedError) as exc:
            raise HostUnavailable(
                "native host not reachable — is the browser running with the "
                "extension loaded? run `browser-manager doctor`"
            ) from exc
        with sock:
            sock.sendall(encode_frame(msg))
            (length,) = struct.unpack("<I", _recv_exactly(sock, 4))
            return decode_frame(_recv_exactly(sock, length))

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
