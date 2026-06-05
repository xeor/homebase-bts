"""Native-messaging wire models. Mirror of schema/native-messaging.schema.json.

Frames on stdin/stdout: uint32 little-endian length prefix + UTF-8 JSON body.
"""

from __future__ import annotations

import asyncio
import struct
import sys
from typing import Annotated, BinaryIO, Literal

from pydantic import BaseModel, Field, TypeAdapter

from browser_manager.models import Profile


class _Msg(BaseModel):
    request_id: str


class EnsureProfile(_Msg):
    type: Literal["ensure_profile"] = "ensure_profile"
    profile: Profile


class FocusProfile(_Msg):
    type: Literal["focus_profile"] = "focus_profile"
    profile_id: str


class SnapshotRequest(_Msg):
    type: Literal["snapshot_request"] = "snapshot_request"
    profile_id: str


class SnapshotTab(BaseModel):
    browser_tab_id: int
    url: str
    title: str | None = None
    pinned: bool = False
    active: bool = False
    index: int


class ProfileSnapshot(BaseModel):
    type: Literal["profile_snapshot"] = "profile_snapshot"
    request_id: str | None = None
    profile_id: str
    browser: str
    window_id: int | None = None
    group_id: int | None = None
    tabs: list[SnapshotTab]


class EnsureResult(_Msg):
    type: Literal["ensure_result"] = "ensure_result"
    ok: bool
    error: str | None = None
    created_tabs: int = 0
    existing_tabs: int = 0
    moved_tabs: int = 0
    removed_tabs: int = 0
    group_created: bool = False
    focused: bool = False


Message = Annotated[
    EnsureProfile | FocusProfile | SnapshotRequest | ProfileSnapshot | EnsureResult,
    Field(discriminator="type"),
]
_adapter: TypeAdapter[Message] = TypeAdapter(Message)


def read_message(stream: BinaryIO = sys.stdin.buffer) -> Message | None:
    """Read one length-prefixed frame. None on clean EOF."""
    header = stream.read(4)
    if not header:
        return None
    if len(header) != 4:
        raise EOFError("truncated native-messaging length prefix")
    (length,) = struct.unpack("<I", header)
    body = stream.read(length)
    if len(body) != length:
        raise EOFError("truncated native-messaging body")
    return _adapter.validate_json(body)


def write_message(msg: Message, stream: BinaryIO = sys.stdout.buffer) -> None:
    body = msg.model_dump_json(by_alias=True).encode("utf-8")
    stream.write(struct.pack("<I", len(body)))
    stream.write(body)
    stream.flush()


def encode_frame(msg: Message) -> bytes:
    """uint32 little-endian length prefix + UTF-8 JSON body."""
    body = _adapter.dump_json(msg, by_alias=True)
    return struct.pack("<I", len(body)) + body


def decode_frame(body: bytes) -> Message:
    return _adapter.validate_json(body)


async def read_frame(reader: asyncio.StreamReader) -> Message:
    """Read one frame from an asyncio stream. Raises IncompleteReadError on EOF."""
    header = await reader.readexactly(4)
    (length,) = struct.unpack("<I", header)
    body = await reader.readexactly(length)
    return _adapter.validate_json(body)
