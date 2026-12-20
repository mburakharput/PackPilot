"""Read-only source-stage evidence: fresh inspection never implies build approval."""


def fresh_inspection_verified(*, error, component_required, source_mode, commit):
    """Only current successful, unambiguous inspection unlocks source navigation.

    The controller separately verifies current request_id and source context;
    this predicate must never treat cached repository display facts as proof.
    """
    return bool(not error and not component_required and
                (source_mode != 'github' or bool(str(commit or '').strip())))
