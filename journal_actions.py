"""Small UI-independent journal commands shared by the main window."""


def toggle_detail_log(window):
    """Reverse the user's detail preference using the existing view handler."""
    window._set_detail_log_visible(not window.log_detail_visible)
