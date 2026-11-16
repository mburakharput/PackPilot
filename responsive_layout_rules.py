"""Pure responsive column rules for the existing PackPilot r88 layouts.

Keep viewport threshold decisions separate from Qt widget manipulation. This
module must remain importable without a QApplication or PySide6 dependency.
"""


def expert_card_columns(stage_width: int) -> int:
    """Expert stage chooser: switch to two columns at 650 px."""
    return 1 if stage_width < 650 else 2


def automatic_card_columns(content_width: int) -> int:
    """Automatic action cards: switch to two columns at 752 px."""
    return 1 if content_width < 752 else 2
