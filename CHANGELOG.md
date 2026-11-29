# Changelog

## 0.2.2

- A continuous stream (MPEG-TS, some radio) is counted as one provider connection for each screen watching it, so the
  login's limit is kept and the next screen is told why it cannot watch.
- Changing channel quickly no longer ends in "every connection is in use": the relay lets go of what the same card
  asked for before.
- A channel is no longer remembered as the wrong kind after its source answered with an error or not at all.
- A playlist that starts with a byte-order mark plays.
- Removing the last entry and adding one again brings the card back without a restart.
- Old guide files are deleted, and removing an entry deletes its cache files and saved choices.

## 0.2.1 (29 November 2026)

A code review found these. Each fix has a test that fails without it.

| What changed | Why |
|---|---|
| The relay keeps playlist addresses apart from video segment addresses, so a playlist being watched, or one that can be switched to, is not pushed out. | Channels with several quality levels stopped after two to three hours with "this stream has ended". |
| When the card leaves the page, or another channel is chosen, a start still on its way is dropped and its stream is released. Old retries are cancelled. | A channel could start playing with no card on screen, holding one of the login's connections. An old channel's retry could also stop the newly chosen one. |
