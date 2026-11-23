"""Safe display-only source facts in repositories with several components."""

CARD_FIELDS = ("name", "version", "publisher", "technology", "icon", "app_id")

def preserve_ambiguous_preview(profile):
    """Keep source-declared hints visible while refusing to choose a build target.

    Callers MUST retain component-required gates for packaging and publishing.
    Empty fields stay empty; other component values are never invented here.
    """
    result = dict(profile)
    result["_component_ambiguous"] = True
    result["_build_target_authorized"] = False
    return result
