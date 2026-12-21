"""Evidence-only row progress and bounded responsive journal geometry.

The journal displays a live operation's actual completed/total measurements.
Unknown duration is not a percentage.  Geometry is presentation-only.
"""


def stage_viewport_height(count, row_height=22):
    """Fit 1-5 stages (plus heading) without scrolling; bound larger plans."""
    count = max(0, int(count))
    return 8 + 20 + row_height * min(count, 5)


def journal_height(stage_count, *, detail=False, window_height=768):
    """Use an identical outer footprint for compact and detailed views."""
    normal = max(176, 105 + stage_viewport_height(stage_count)) if stage_count else 176
    # Detail changes the inner content, never the journal geometry.
    return normal


def detail_view_height(journal_pixels):
    # Header + progress/footer + 2px margins remain visible.
    return max(82, int(journal_pixels) - 79)


def observed_substep_percent(event):
    """Accept only genuine bounded work counters, never elapsed time or guesses."""
    if not isinstance(event, dict):
        return None
    completed, total = event.get('completed'), event.get('total')
    if type(completed) is not int or type(total) is not int or not total or not 0 <= completed <= total:
        return None
    if event.get('unit') not in ('bytes', 'tests', 'files', 'steps', 'items'):
        return None
    return min(99, completed * 100 // total)


# Maps producer-reported work phases to real action rows.  A route that is not
# active must never receive the percentage from another kind of operation.
PHASE_SUBSTEPS = {
    'source-preparation': ('expert-source', 'inspect'),
    'source-copy': ('expert-source', 'inspect'),
    'project-tests': ('expert-test', 'run'),
    'technology-build': ('expert-build', 'run'),
}


def measured_substep(event):
    percent = observed_substep_percent(event)
    key = PHASE_SUBSTEPS.get(event.get('phase')) if isinstance(event, dict) else None
    return (*key, percent) if key is not None and percent is not None else None
