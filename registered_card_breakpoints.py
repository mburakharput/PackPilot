"""Pure compact/wide layout decisions for the registered application card.

All widths are the Uygulamalarım scroll viewport, not monitor pixels.
The full-width stacked action row can fit four buttons much earlier than
its side-by-side-with-details counterpart.
"""


def card_layout_for_width(viewport_width: int) -> tuple[bool, int]:
    """Keep two-by-two actions beside identity when they fit; stack on small widths."""
    width = max(0, int(viewport_width))
    return width >= 900, (2 if width >= 420 else 1)
