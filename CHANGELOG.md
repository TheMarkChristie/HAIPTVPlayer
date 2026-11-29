# Changelog

## 0.2.1 (29 November 2026)

A code review found these. Each fix has a test that fails without it.

| What changed | Why |
|---|---|
| The relay keeps playlist addresses apart from video segment addresses, so a playlist being watched, or one that can be switched to, is not pushed out. | Channels with several quality levels stopped after two to three hours with "this stream has ended". |
| When the card leaves the page, or another channel is chosen, a start still on its way is dropped and its stream is released. Old retries are cancelled. | A channel could start playing with no card on screen, holding one of the login's connections. An old channel's retry could also stop the newly chosen one. |
