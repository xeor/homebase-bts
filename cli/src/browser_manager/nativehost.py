"""Native messaging host entrypoint.

Launched by the browser, not the user. Bridges two channels:

  - native messaging: length-prefixed JSON frames on stdin/stdout to the
    extension (Chrome owns this process's lifecycle).
  - a unix socket (config.host_sock()) that short-lived `browser-manager`
    commands connect to.

A request from the CLI is forwarded to the extension and the matching reply
(by request_id) is routed back to that CLI connection. Nothing but native
messaging frames may go to stdout — logs go to a file. Exits when stdin closes
(browser gone).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import sys

from browser_manager import config
from browser_manager.protocol import EnsureResult, Message, encode_frame, read_frame

log = logging.getLogger("browser_manager.host")

REPLY_TIMEOUT = 30.0


class Bridge:
    def __init__(self) -> None:
        self.pending: dict[str, asyncio.Future[Message]] = {}
        self._stdout = sys.stdout.buffer

    def _to_extension(self, msg: Message) -> None:
        self._stdout.write(encode_frame(msg))
        self._stdout.flush()

    async def handle_cli(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            msg = await read_frame(reader)
        except (asyncio.IncompleteReadError, ValueError) as exc:
            log.warning("bad CLI request: %s", exc)
            writer.close()
            return

        request_id = msg.request_id or ""
        loop = asyncio.get_running_loop()
        future: asyncio.Future[Message] = loop.create_future()
        self.pending[request_id] = future
        log.info("CLI -> extension %s id=%s", msg.type, request_id)
        self._to_extension(msg)

        reply: Message
        try:
            reply = await asyncio.wait_for(future, timeout=REPLY_TIMEOUT)
        except TimeoutError:
            reply = EnsureResult(request_id=request_id, ok=False, error="extension timeout")
        finally:
            self.pending.pop(request_id, None)

        writer.write(encode_frame(reply))
        with contextlib.suppress(ConnectionError):
            await writer.drain()
        writer.close()

    async def read_extension(self, reader: asyncio.StreamReader) -> None:
        while True:
            try:
                msg = await read_frame(reader)
            except asyncio.IncompleteReadError:
                log.info("stdin closed; browser gone")
                return
            request_id = msg.request_id
            future = self.pending.get(request_id) if request_id else None
            if future and not future.done():
                future.set_result(msg)
            else:
                log.debug("unsolicited message from extension: %s", msg.type)


def _setup_logging() -> None:
    config.ensure_dirs()
    logging.basicConfig(
        filename=str(config.log_file()),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


async def amain() -> None:
    _setup_logging()
    sock_path = config.host_sock()
    with contextlib.suppress(FileNotFoundError):
        os.unlink(sock_path)

    bridge = Bridge()
    loop = asyncio.get_running_loop()
    reader = asyncio.StreamReader()
    await loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(reader), sys.stdin.buffer)
    server = await asyncio.start_unix_server(bridge.handle_cli, path=str(sock_path))
    os.chmod(sock_path, 0o600)
    log.info("native host started; socket=%s", sock_path)
    try:
        async with server:
            await bridge.read_extension(reader)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(sock_path)
        log.info("native host stopped")


def main() -> None:
    asyncio.run(amain())
