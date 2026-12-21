"""Shared, presentation-only sizing for PackPilot's Expert/Release editor forms.

The approved Expert stage source layout has 520x44 fields and 240 px captions;
Release Center uses the same field height, but flexible captions. Never
replace a field's fixed dimensions or change the inputs' content/signals.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractSpinBox, QComboBox, QFormLayout,
                              QLabel, QLineEdit, QPushButton)

EDITOR_HEIGHT = 44
RELEASE_ROW_SPACING = 8
EXPERT_ROW_SPACING = 12


def normalize_editor_form(form: QFormLayout, *, expert: bool = False) -> None:
    """Unify row rhythm while preserving wrapped help and fixed-size stage fields."""
    form.setVerticalSpacing(EXPERT_ROW_SPACING if expert else RELEASE_ROW_SPACING)
    form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    for row in range(form.rowCount()):
        label_item = form.itemAt(row, QFormLayout.LabelRole)
        label = label_item.widget() if label_item else None
        if isinstance(label, QLabel):
            label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            if not expert:
                label.setWordWrap(True)
        field_item = form.itemAt(row, QFormLayout.FieldRole)
        if field_item is None:
            continue
        def normalize(item):
            widget = item.widget()
            nested = item.layout()
            if isinstance(widget, (QLineEdit, QComboBox, QAbstractSpinBox, QPushButton)):
                # Do not undo a deliberately fixed size, e.g. a 520x44 stage field.
                if widget.minimumHeight() < EDITOR_HEIGHT:
                    widget.setMinimumHeight(EDITOR_HEIGHT)
            elif nested is not None:
                for i in range(nested.count()):
                    normalize(nested.itemAt(i))
        normalize(field_item)
