"""The low findings of the 28 Nov 2026 review (Q4-3 to Q4-8), in a real Home Assistant."""
from __future__ import annotations

from homeassistant.core import HomeAssistant

from conftest import DOMAIN, resolve, setup_xtream


async def _stream(ws, msg_id, entry, key, **extra):
    await ws.send_json({"id": msg_id, "type": "iptv_player/stream", "entry_id": entry.entry_id, "key": key, **extra})
    return await ws.receive_json()


async def test_quick_channel_changes_by_one_card_never_fill_the_login(hass: HomeAssistant, provider, hass_ws_client) -> None:
    provider["max"] = 1
    entry, c = await setup_xtream(hass)
    ws = await hass_ws_client(hass)
    first = await _stream(ws, 1, entry, "101", player="tv", turn=1)
    second = await _stream(ws, 2, entry, "102", player="tv", turn=2)          # the first was never released
    assert first["success"] and second["success"], second
    late = await _stream(ws, 3, entry, "201", player="tv", turn=1)            # an earlier press, answered late
    assert not late["success"] and late["error"]["code"] == "superseded"
    other = await _stream(ws, 4, entry, "101", player="phone", turn=1)
    assert not other["success"] and other["error"]["code"] == "busy"          # another card is still refused


async def test_a_release_the_relay_already_made_takes_nothing_from_another_screen(hass: HomeAssistant, provider, hass_ws_client) -> None:
    entry, c = await setup_xtream(hass)
    ws = await hass_ws_client(hass)
    relay = hass.data[DOMAIN]["relay"]
    a = (await _stream(ws, 1, entry, "101", player="tv", turn=1))["result"]
    b = (await _stream(ws, 2, entry, "101", player="phone", turn=1))["result"]
    assert a["token"] == b["token"]
    await _stream(ws, 3, entry, "102", player="tv", turn=2)                   # the relay lets go of 101 for the TV
    await ws.send_json({"id": 4, "type": "iptv_player/release", "token": a["token"], "player": "tv"})   # the TV's late release
    await ws.receive_json()
    assert a["token"] in relay.sessions and relay.sessions[a["token"]].viewers == 1


async def test_a_continuous_stream_counts_one_connection_a_screen(hass: HomeAssistant, provider) -> None:
    entry, c = await setup_xtream(hass)
    relay = hass.data[DOMAIN]["relay"]
    s = relay.open(entry.entry_id, "raw", "raw", "http://streams.example/raw", {}, 1)
    assert relay.room_for_another_reader(s)
    s.pipes = 1
    assert relay.room_for_another_reader(s), "a lone screen reconnecting is let in"
    assert relay.open(entry.entry_id, "raw", "raw", "http://streams.example/raw", {}, 1) is s
    assert not relay.room_for_another_reader(s), "a second screen needs a connection the login does not have"
    s.max_streams = 2
    assert relay.room_for_another_reader(s)
    s.pipes = 2
    assert s.connections == 2


async def test_a_bad_answer_is_not_remembered_as_the_channels_kind(hass: HomeAssistant, provider, aioclient_mock) -> None:
    entry, c = await setup_xtream(hass)
    relay = hass.data[DOMAIN]["relay"]
    aioclient_mock.get("http://streams.example/busy", status=503, text="busy")
    aioclient_mock.get("http://streams.example/radio", content=b"ID3\x04\x00" + bytes(100), headers={"Content-Type": "audio/mpeg"})
    assert await relay.probe_kind("http://streams.example/busy", {}) is None
    assert await relay.probe_kind("http://streams.example/radio", {}) == "raw"


async def test_a_playlist_with_a_byte_order_mark_keeps_its_header(hass: HomeAssistant, provider, aioclient_mock,
                                                                  hass_client_no_auth) -> None:
    entry, c = await setup_xtream(hass)
    aioclient_mock.get("http://streams.example/bom.m3u8", content=b"\xef\xbb\xbf#EXTM3U\n#EXT-X-TARGETDURATION:10\n#EXTINF:10.0,\na.ts\n",
                       headers={"Content-Type": "application/x-mpegurl"})
    s = hass.data[DOMAIN]["relay"].open(entry.entry_id, "bom", "hls", "http://streams.example/bom.m3u8", {}, None)
    client = await hass_client_no_auth()
    text = await (await client.get(s.path)).text()
    assert text.startswith("#EXTM3U"), text[:60]
    assert [x for x in text.splitlines() if x and not x.startswith("#")] and resolve(s.path, text.split()[-1]).endswith(".ts")
