"""Release Center navigation uses the same card as the Expert Mode overview."""
from expert_chooser_card import ExpertChooserCard


class ReleaseNavigationCard(ExpertChooserCard):
    def __init__(self, title, description, route, *, featured=False, dark=True, parent=None):
        super().__init__(route, title, dark=dark, description=description,
                         featured=featured, action_text='EXE seç  →' if title == 'Hazır EXE Yayımla' else 'Aç  →', parent=parent)

    def set_theme(self, dark):
        self.mark.set_theme(dark)
