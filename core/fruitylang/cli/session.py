"""Open a bridge to FL (real ports or FakeFL) for one CLI command."""

from __future__ import annotations

import os
from collections.abc import Generator
from contextlib import contextmanager

from fruitylang.bridge.client import BridgeClient

ENV_FAKE = "FRUITY_FAKE"


def fake_from_env() -> bool:
    return os.environ.get(ENV_FAKE, "").lower() in {"1", "true", "yes"}


def make_client(*, fake: bool, timeout: float) -> BridgeClient:
    if fake:
        from fruitylang.bridge.client import FakeTransport
        from fruitylang.bridge.fakefl import FakeFL

        return BridgeClient(FakeTransport(FakeFL()), timeout=timeout)
    from fruitylang.bridge.rtmidi_transport import RtMidiTransport

    return BridgeClient(RtMidiTransport(), timeout=timeout)


@contextmanager
def bridge(*, fake: bool, timeout: float) -> Generator[BridgeClient]:
    client = make_client(fake=fake, timeout=timeout)
    try:
        client.connect()
        yield client
    finally:
        client.close()
        if fake:
            transport = client.transport
            fake_fl = getattr(transport, "fake", None)
            if fake_fl is not None:
                fake_fl.stop()
