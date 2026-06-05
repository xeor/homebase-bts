import asyncio
import io
import struct

import pytest

from browser_manager.models import Profile
from browser_manager.nativehost import Bridge
from browser_manager.protocol import (
    MAX_FRAME_BYTES,
    EnsureProfile,
    EnsureResult,
    decode_frame,
    encode_frame,
    read_message,
)


class _FakeWriter:
    def __init__(self) -> None:
        self.buf = bytearray()
        self.closed = False

    def write(self, data: bytes) -> None:
        self.buf.extend(data)

    async def drain(self) -> None:
        pass

    def close(self) -> None:
        self.closed = True


def _profile() -> Profile:
    return Profile.model_validate(
        {"schema": 1, "id": "vacation", "tabs": [{"url": "https://maps.google.com/"}]}
    )


async def _roundtrip() -> EnsureResult:
    bridge = Bridge()
    reader = asyncio.StreamReader()
    reader.feed_data(encode_frame(EnsureProfile(request_id="abc", profile=_profile())))
    reader.feed_eof()
    writer = _FakeWriter()

    def fake_to_extension(msg):
        # Simulate the extension replying to the forwarded request.
        bridge.pending[msg.request_id].set_result(
            EnsureResult(request_id=msg.request_id, ok=True, created_tabs=1, group_created=True)
        )

    bridge._to_extension = fake_to_extension  # type: ignore[method-assign]
    await bridge.handle_cli(reader, writer)

    (length,) = struct.unpack("<I", bytes(writer.buf[:4]))
    reply = decode_frame(bytes(writer.buf[4 : 4 + length]))
    assert isinstance(reply, EnsureResult)
    assert writer.closed
    return reply


def test_bridge_forwards_request_and_routes_reply():
    reply = asyncio.run(_roundtrip())
    assert reply.ok
    assert reply.created_tabs == 1
    assert reply.group_created


def test_frame_round_trip():
    msg = EnsureResult(request_id="x", ok=True, created_tabs=3)
    frame = encode_frame(msg)
    (length,) = struct.unpack("<I", frame[:4])
    assert length == len(frame) - 4
    back = decode_frame(frame[4:])
    assert isinstance(back, EnsureResult)
    assert back.created_tabs == 3


def test_read_message_rejects_oversized_frame():
    stream = io.BytesIO(struct.pack("<I", MAX_FRAME_BYTES + 1))
    with pytest.raises(ValueError, match="frame too large"):
        read_message(stream)
