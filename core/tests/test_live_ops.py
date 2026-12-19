"""The FL-side ops the Studio calls directly, run against the simulated FL."""

# pyright: basic

from __future__ import annotations

import pytest

from fruitylang.bridge.client import BridgeClient, BridgeError
from fruitylang.bridge.fakefl import FakeFL
from fruitylang.ops.registry import LIVE_CALLS, LIVE_OPS


def test_play_notes_sounds_several_channels_at_once(client: BridgeClient, fake: FakeFL) -> None:
    client.call("channels.play_notes", {"notes": [[0, 60, 100], [1, 64, 90], [0, 60, 0]]})
    assert fake.project.channels[0].notes == [(60, 100), (60, 0)]
    assert fake.project.channels[1].notes == [(64, 90)]


def test_play_notes_clamps_and_skips_channels_that_arent_there(
    client: BridgeClient, fake: FakeFL
) -> None:
    client.call("channels.play_notes", {"notes": [[0, 300, 500], [99, 60, 100], [-1, 60, 100]]})
    assert fake.project.channels[0].notes == [(127, 127)]
    assert sum(len(c.notes) for c in fake.project.channels) == 1


@pytest.mark.parametrize("notes", ["x", None, [[0, 60, 100]] * 65])
def test_play_notes_refuses_bad_lists(client: BridgeClient, notes: object) -> None:
    with pytest.raises(BridgeError, match="up to 64"):
        client.call("channels.play_notes", {"notes": notes})


def test_channel_editor_uses_the_channel_form(client: BridgeClient, fake: FakeFL) -> None:
    client.call("channels.show_editor", {"index": 2})
    assert fake.project.selected_channel == 2 and fake.project.shown == [("channel", 2, -1)]
    with pytest.raises(BridgeError):
        client.call("channels.show_editor", {"index": 99})


def test_mixer_editor_opens_an_effect(client: BridgeClient, fake: FakeFL) -> None:
    fake.project.mixer[3].plugins[1] = [["Mix", 0.25]]
    assert client.call("mixer.show_editor", {"index": 3, "slot": 1}) == {"plugin": "Fake Plugin"}
    assert fake.project.shown == [("mixer", 3, 1)]
    with pytest.raises(BridgeError, match="no plugin"):
        client.call("mixer.show_editor", {"index": 3, "slot": 4})
    with pytest.raises(BridgeError):
        client.call("mixer.show_editor", {"index": 3, "slot": 10})


def test_presets_step_both_ways(client: BridgeClient, fake: FakeFL) -> None:
    fake.project.mixer[3].plugins[1] = [["Mix", 0.25]]
    fake.project.mixer[1].plugins[-1] = [["Cutoff", 0.5]]
    client.call("plugin.preset", {"index": 3, "slot": 1, "by": 1})
    client.call("plugin.preset", {"index": 3, "slot": 1, "by": 1})
    client.call("plugin.preset", {"index": 3, "slot": 1, "by": -1})
    assert fake.project.presets == {(3, 1): 1}
    client.call("plugin.preset", {"index": 1, "slot": -1, "by": -1})
    assert fake.project.presets[(1, -1)] == -1
    with pytest.raises(BridgeError):
        client.call("plugin.preset", {"index": 3, "slot": 1, "by": 2})
    with pytest.raises(BridgeError, match="no plugin"):
        client.call("plugin.preset", {"index": 5, "slot": 1, "by": 1})


def test_arrangement_loop_selects_a_range_of_the_playlist(
    client: BridgeClient, fake: FakeFL
) -> None:
    out = client.call("arrangement.loop", {"start": 768, "end": 1536})
    assert fake.project.selection == [768, 1536]
    assert out == {"start": 768, "end": 1536, "live": 768}
    client.call("arrangement.loop", {"start": 384})
    assert fake.project.selection == [384, 384], "no end: never before the start"
    with pytest.raises(BridgeError):
        client.call("arrangement.loop", {"start": -1, "end": 5})


def test_every_live_op_has_a_handler_and_every_call_a_fake() -> None:
    assert {"channels.play_notes", "mixer.show_editor", "plugin.preset", "arrangement.loop"} <= (
        LIVE_OPS
    )
    assert "channels.showCSForm" in LIVE_CALLS and "channels.showEditor" not in LIVE_CALLS
    fl = FakeFL()
    try:
        mods = fl._build_modules()
        for call in LIVE_CALLS:
            mod, name = call.split(".")
            if call in {"mixer.getTrackPeaks", "plugins.getParamValueString"}:
                continue
            if mod in mods and call not in {"general.getChangedFlag", "transport.globalTransport"}:
                assert hasattr(mods[mod], name), call
    finally:
        fl.stop()
