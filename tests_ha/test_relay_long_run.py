"""A channel watched for hours. A player reads the master playlist once and from then on only the playlist it chose, and
every poll of that one brings new segment addresses. The relay remembered playlists and segments in one capped list,
oldest out first, so after about 3,000 segments (2 to 3 hours) the playlist being watched answered 404 "this stream has
ended" and the channel stopped."""
from __future__ import annotations

from homeassistant.core import HomeAssistant

from conftest import STREAMS, resolve, setup_xtream

HLS = {"Content-Type": "application/x-mpegurl"}
MASTER = ('#EXTM3U\n'
          '#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs",NAME="Text",DEFAULT=YES,URI="v/103/text.m3u8"\n'
          '#EXT-X-STREAM-INF:BANDWIDTH=800000,SUBTITLES="subs"\nv/103/low.m3u8\n'
          '#EXT-X-STREAM-INF:BANDWIDTH=3000000,SUBTITLES="subs"\nv/103/high.m3u8\n')


def window(name: str, first: int, count: int = 30) -> str:
    segments = "".join(f"#EXTINF:3.2,\n{name}_{n}.ts\n" for n in range(first, first + count))
    return f"#EXTM3U\n#EXT-X-TARGETDURATION:4\n#EXT-X-MEDIA-SEQUENCE:{first}\n{segments}"


def addresses(playlist: str) -> list[str]:
    return [line for line in playlist.splitlines() if line and not line.startswith("#")]


async def test_playlists_outlast_any_number_of_segments(hass: HomeAssistant, provider, aioclient_mock, hass_ws_client,
                                                        hass_client_no_auth) -> None:
    from custom_components.iptv_player.relay import URLS_MAX

    entry, c = await setup_xtream(hass)
    polls = {"low": 0}

    async def sliding(method, url, data):
        from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

        polls["low"] += 1      # the live window moves on by one segment each time it is asked for
        return AiohttpClientMockResponse(method, url, text=window("low", polls["low"]), headers=HLS)

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{STREAMS}/live/user/secret/103.m3u8", text=MASTER, headers=HLS)
    aioclient_mock.get(f"{STREAMS}/live/user/secret/v/103/low.m3u8", side_effect=sliding)
    for name in ("high", "text"):
        aioclient_mock.get(f"{STREAMS}/live/user/secret/v/103/{name}.m3u8", text=window(name, 1, 3), headers=HLS)
    aioclient_mock.get(f"{STREAMS}/live/user/secret/v/103/low_{URLS_MAX + 200 + 29}.ts", content=b"G" * 188,
                       headers={"Content-Type": "video/mp2t"})

    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "iptv_player/stream", "entry_id": entry.entry_id, "key": "103"})
    s = (await ws.receive_json())["result"]
    client = await hass_client_no_auth()
    master = await (await client.get(s["url"])).text()
    subtitles = resolve(s["url"], master.split('URI="')[1].split('"')[0])
    low, high = (resolve(s["url"], ref) for ref in addresses(master))

    # one new segment a poll, until more segments have gone by than the relay remembers
    for n in range(URLS_MAX + 200):
        resp = await client.get(low)
        assert resp.status == 200, f"the watched playlist answered {resp.status} at poll {n + 1}"
        variant = await resp.text()

    # the newest segment still plays
    resp = await client.get(resolve(low, addresses(variant)[-1]))
    assert resp.status == 200
    assert await resp.read() == b"G" * 188
    # the playlists the player has not asked for yet are there when it changes quality or turns subtitles on
    for other in (high, subtitles):
        assert (await client.get(other)).status == 200, other

    session = hass.data["iptv_player"]["relay"].sessions[s["token"]]
    assert len(session.urls) <= URLS_MAX          # segment addresses still age out
    assert len(session.keys) <= URLS_MAX + 3


def test_playlist_addresses_are_bounded_and_the_watched_one_is_kept() -> None:
    """A provider that puts a new token in a playlist address every time cannot grow the session without end, and the
    playlist being polled is never the one dropped."""
    from custom_components.iptv_player.relay import LISTS_MAX, Session

    s = Session("t", "e", "103", "hls", "http://streams.example/m.m3u8", {})
    watched = s.register("http://streams.example/low.m3u8", True).rsplit("/", 1)[1].removesuffix(".m3u8")
    for n in range(LISTS_MAX * 2):
        s.register(f"http://streams.example/report.m3u8?token={n}", True)
        s.lists.move_to_end(watched)       # what a poll of it does
    assert len(s.lists) <= LISTS_MAX and watched in s.lists
    assert len(s.keys) == len(s.lists) + len(s.urls)
