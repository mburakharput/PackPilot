"""Fail-closed Expert Mode forward-navigation evidence, independent of UI widgets."""

ORDER = ('expert-source', 'expert-config', 'expert-customize', 'expert-test',
         'expert-build', 'expert-package', 'expert-sign', 'expert-release')


def evidence(host):
    """Return completion state for the current selection; never infer from a visit."""
    context = host._expert_profile_context()
    source = bool(context[2] and not getattr(host, '_expert_source_pending', False)
                  and not getattr(host, '_source_component_required', False)
                  and not getattr(host, '_expert_source_error', False))
    checked = source and getattr(host, '_expert_source_checked_context', None) == context
    commit = getattr(host, '_expert_source_commit', '')
    if context[1] == 'github':
        checked = bool(checked and commit and getattr(host, '_expert_source_checked_commit', None) == commit)
    config = (checked and getattr(host, '_expert_configuration_checked_context', None) == context
              and getattr(host, '_expert_configuration_checked_values', None) ==
              {k: v.text().strip() for k, v in getattr(host, 'expert_profile_inputs', {}).items()})
    verified = getattr(host, '_expert_package_customization_verified', None)
    customization = bool(config and verified and verified[0] == context
                         and callable(getattr(host, 'package_customization_read', None))
                         and verified[1] == host.package_customization_read())
    if context[1] == 'github':
        customization = customization and getattr(host, '_expert_package_approval_commit', None) == commit
    last_test = getattr(host, '_expert_last_test', None)
    tested = bool(customization and last_test and last_test[:2] ==
                  (context, commit)
                  and (last_test[2] is True or (type(last_test[2]) is int and last_test[2] == 0)
                       or getattr(last_test[2], 'passed', False)))
    # A verified generic build receipt is a stronger signal than transient
    # progress strings. Bind it to the exact build-time source selection.
    built = bool(tested and getattr(host, '_expert_build_verified_context', None) == context
                 and getattr(host, '_expert_build_verified_version', None) == host.version.text().strip())
    if context[1] == 'github':
        built = built and getattr(host, '_expert_build_verified_commit', None) == commit
    # The generic workflow verifies the output package with its own receipt.
    packaged = built
    # Do not infer signing or publishing from merely having a local key.
    recovered_sign = getattr(host, '_expert_recovered_signed', None)
    recovered_signed = bool(
        isinstance(recovered_sign, tuple) and len(recovered_sign) == 4
        and recovered_sign[0] == context
        and recovered_sign[1] == host.version.text().strip()
        and recovered_sign[2] and recovered_sign[3]
    )
    # A recovered detached signature can open the NEXT review page, but it
    # never backfills missing source/test/build proof or authorizes publishing.
    external_signed = getattr(host, '_expert_external_signed', None)
    # A verified external Ed25519 signature completes the LOCAL signing action,
    # not test/build/package gates and never authorizes a GitHub publication.
    local_signed = bool(isinstance(external_signed, tuple)
                        and len(external_signed) == 3
                        and all(isinstance(value, str) and value for value in external_signed))
    signed = bool((packaged and getattr(host, '_expert_sign_verified_context', None) == context)
                  or recovered_signed or local_signed)
    return dict(zip(ORDER, (checked, config, customization, tested, built, packaged, signed, False)))


def may_advance(host, current, destination):
    if current not in ORDER or destination not in ORDER:
        return True
    if ORDER.index(destination) <= ORDER.index(current):
        return True
    if getattr(host, 'thread', None) is not None:
        return False
    state = evidence(host)
    return all(state[route] for route in ORDER[ORDER.index(current):ORDER.index(destination)])
