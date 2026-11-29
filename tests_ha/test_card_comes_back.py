"""Q4-7: after the last entry has gone, the next one brings the card back without a restart."""
from __future__ import annotations

from unittest.mock import patch

from homeassistant.core import HomeAssistant


async def test_the_card_is_added_again_only_after_it_was_removed(hass: HomeAssistant, enable_custom_integrations) -> None:
    import custom_components.iptv_player as iptv

    added = []

    async def add(hass_):
        added.append(1)
        hass_.data[iptv._CARD_ON] = True

    class Stop(Exception):
        pass

    with patch.object(iptv, "_async_add_card", add), patch.object(iptv, "IPTVCoordinator", side_effect=Stop):
        for state, expected in ((None, 0), (True, 0), (False, 1)):
            hass.data.pop(iptv._CARD_ON, None)
            if state is not None:
                hass.data[iptv._CARD_ON] = state
            try:
                await iptv.async_setup_entry(hass, object())
            except Stop:
                pass
            assert len(added) == expected, state
