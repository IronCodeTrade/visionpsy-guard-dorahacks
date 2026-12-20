"""Minimal screenshot-and-click browser interface for VisionPsy-Guard.

Strictly enforces Track 02 Computer Use rules: the agent can ONLY capture
screenshots and dispatch mouse clicks at (x, y) coordinates. It has zero
access to DOM selectors, element handles, or hidden page data.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol


class ScreenDriver(Protocol):
    def screenshot(self, path: str | Path) -> Path:
        ...

    def click(self, x: int, y: int) -> None:
        ...


class PlaywrightScreenDriver:
    """Thin wrapper around a Playwright Page exposing only screenshot() and click(x, y)."""

    def __init__(self, page: object) -> None:
        self._page = page

    def screenshot(self, path: str | Path) -> Path:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        self._page.screenshot(path=str(out))  # type: ignore[attr-defined]
        return out

    def click(self, x: int, y: int) -> None:
        self._page.mouse.click(float(x), float(y))  # type: ignore[attr-defined]
        self._page.wait_for_timeout(150)  # type: ignore[attr-defined]
