"""Open signing file pickers at the operator's registered build output when possible."""
from pathlib import Path


def _directory(value):
    try:
        path = Path(str(value).strip()).expanduser()
        if path.is_dir() and not path.is_symlink() and not path.is_junction():
            from local_source_prepare import _path_has_link_component
            if not _path_has_link_component(path):
                return str(path)
    except (OSError, ValueError, TypeError):
        pass
    return None


def preferred_signing_folder(host):
    """UI target, then saved global build target, then app target, then home."""
    # The visible target is the most recent output folder for the active workflow.
    field = getattr(host, 'expert_package_output_folder', None)
    if field is not None:
        try:
            selected = _directory(field.text())
        except (AttributeError, RuntimeError):
            selected = None
        if selected:
            return selected
    from output_paths import startup_output_root
    shared = startup_output_root()
    if shared is not None:
        selected = _directory(shared)
        if selected:
            return selected
    # Legacy per-application target if no global target was configured.
    try:
        from catalog import APPLICATIONS
        name = host.app_choice.currentText()
        if name in APPLICATIONS:
            selected = _directory(host._output_destination(APPLICATIONS[name]))
            if selected:
                return selected
    except (AttributeError, KeyError, OSError, ValueError, RuntimeError):
        pass
    from output_paths import DEFAULT_OUTPUT_FOLDER, desktop_path
    return (_directory(desktop_path() / DEFAULT_OUTPUT_FOLDER)
            or _directory(Path.home()) or str(Path.home()))
