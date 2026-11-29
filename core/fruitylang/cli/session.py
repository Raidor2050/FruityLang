"""The doctor's view of the FL link, through the daemon (which owns the ports, D9)."""

from __future__ import annotations

from typing import Any

from fruitylang.bridge.client import BridgeError, LinkInfo
from fruitylang.cli import remote


class RemoteBridge:
    """Just enough of ``BridgeClient`` for ``setup.doctor``: connect, ping, close."""

    def __init__(self, *, fake: bool) -> None:
        self.fake = fake
        self.link: LinkInfo | None = None
        self._rtts: list[float] = []

    def connect(self) -> LinkInfo:
        try:
            info: dict[str, Any] = remote.call("probe", {}, fake=self.fake)
        except remote.RpcError as e:
            raise BridgeError(e.code, e.message) from None
        self._rtts = [float(x) / 1000 for x in info.get("rtts_ms", [])]
        self.link = LinkInfo(
            script_version=str(info.get("script", "?")),
            proto=int(info.get("proto", 0)),
            api=int(info.get("api", 0)),
            fl_version=str(info.get("fl", "")),
            ops=frozenset(str(o) for o in info.get("ops", [])),
        )
        return self.link

    def ping(self) -> float:
        """Round trips are measured inside the daemon, next to the ports."""
        return self._rtts.pop(0) if self._rtts else 0.0

    def close(self) -> None:
        pass
