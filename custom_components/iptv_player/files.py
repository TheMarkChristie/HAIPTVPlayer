"""The files an entry keeps in Home Assistant's cache folder. Pure Python."""
from __future__ import annotations

import os


def remove_cache_files(folder: str, entry_id: str, keep: set[str] | None) -> list[str]:
    """Delete an entry's files in the cache folder and say which. With keep (the guide files of its present sources)
    only its other guide files go: the catalogue and what is kept stay. With keep None, everything of the entry goes.
    A guide's name carries its address, and the provider's address carries the password, so a new password or a
    removed address used to leave its file behind (28 Nov 2026 review, Q4-8)."""
    removed: list[str] = []
    try:
        names = os.listdir(folder)
    except OSError:
        return removed
    for name in names:
        if not name.startswith(entry_id + "-"):
            continue
        path = os.path.join(folder, name)
        if keep is not None and (not name.endswith((".xml", ".xml.part")) or path in keep):
            continue
        try:
            os.remove(path)
            removed.append(name)
        except OSError:
            pass
    return removed
