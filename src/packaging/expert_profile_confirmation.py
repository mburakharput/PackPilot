"""Keep verified Expert project profile evidence coherent after package edits.

This module owns no UI and never infers source authenticity from a saved value.
"""
from pathlib import Path


def synchronize_package_identity(host, values):
    """Update changed package identity fields; revalidate before restoring approval.

    Return True if the previously approved project profile remains approved.
    Only a current, source-checked context may be reapproved.
    """
    fields = getattr(host, 'expert_profile_inputs', {})
    modified = False
    for key in ('name', 'publisher'):
        field = fields.get(key)
        value = str(values.get(key) or '').strip()
        if field is not None and value and field.text().strip() != value:
            field.setText(value)
            host._edit_expert_profile(key, value)
            modified = True
    if not modified:
        return getattr(host, '_expert_configuration_checked_context', None) == host._expert_profile_context()
    context = host._expert_profile_context()
    if getattr(host, '_expert_source_checked_context', None) != context:
        return False
    from expert_project_profile import validation_problems
    from source_package_adapter import supported_customization_adapter
    checked = {key: field.text().strip() for key, field in fields.items()}
    local_exists = (Path(context[2]).expanduser().exists()
                    if context[2] and context[1] == 'computer' else True)
    detected = getattr(host, '_expert_source_detected_profile', {})
    adapter = supported_customization_adapter(detected)
    if validation_problems(context, checked, local_exists=local_exists,
                           payload_recipe=adapter == 'inno-payload',
                           source_version_locked=detected.get('_version_editable') is False):
        return False
    host._expert_configuration_checked_context = context
    host._expert_configuration_checked_values = dict(checked)
    if hasattr(host, 'expert_configuration_result'):
        host.expert_configuration_result.setText('✓ Proje yapılandırması doğrulandı.')
        host.expert_configuration_result.show()
    return True
