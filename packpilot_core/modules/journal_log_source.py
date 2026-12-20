"""Select the existing journal evidence stream without hiding operation logs.

Source-inspection records take precedence only when that view actually contains
records. A stale source-inspection flag must not replace a completed operation's
technical log with an empty placeholder.
"""


def select_journal_lines(operation_lines, source_lines, source_inspection_active=False):
    """Return the authoritative existing stream; never mutate or invent evidence."""
    if source_inspection_active and source_lines:
        return source_lines
    return operation_lines
