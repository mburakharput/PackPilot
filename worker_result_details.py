"""Pure, Qt-free formatting of persisted workflow result details.

No disk or network access, no mutation of queue records, no release authorization.
The actual queue write and evidence verification remain in MainWindow._finished.
"""


def prepare_history_details(lines, stage_results, *, is_source,
                            cleanup_detail=None, release_readiness=None,
                            source_receipt=None, candidate=None):
    """Return (human-readable details, queue stage IDs) for an observed run."""
    workspace_notice = next((line.split(': ', 1)[1] for line in lines
                             if line.startswith('Başarısız çalışma alanı yeniden deneme için korundu: ')), '')
    cleanup_status = next((line.split(';', 1)[0].split('=', 1)[1]
                           for line in reversed(lines) if line.startswith('WORKSPACE_CLEANUP=')), '')
    cleanup_workspace = next((line.split('workspace path: ', 1)[1].split(';', 1)[0]
                              for line in lines if line.startswith('WORKSPACE_CLEANUP=')
                              and 'workspace path: ' in line), '')
    source_commit = next((line.split(': ', 1)[1] for line in lines
                          if line.startswith('GitHub commit doğrulandı: ')), '')
    stage_detail = ' / '.join(f'{item["number"]}:{item["status"]}' for item in stage_results)
    details = []
    if workspace_notice:
        details.append('Yeniden deneme alanı: ' + workspace_notice)
    elif cleanup_workspace:
        details.append('Temizlik başarısız çalışma alanı: ' + cleanup_workspace)
    if cleanup_detail:
        details.append('Temizlik kodu: ' + str(cleanup_detail.get('code'))
                       + ' · Yol: ' + str(cleanup_detail.get('failed_path'))
                       + ' · Neden: ' + str(cleanup_detail.get('reason')))
    if cleanup_status:
        details.append('Geçici çalışma alanı temizliği: ' + cleanup_status)
    if release_readiness:
        details.append('Yayın onay hazırlığı: ' +
                       ('hazır' if release_readiness.get('ready_for_approval') else 'kapalı'))
        if release_readiness.get('reasons'):
            details.append('Yayın engelleri: ' + '; '.join(release_readiness['reasons']))
    if source_commit:
        details.append('Kaynak commit: ' + source_commit)
    if source_receipt:
        details.append('Yerel kaynak: ' + ','.join(source_receipt.get('technology', {}).get('all', []))
                       + ' · sha256 ' + source_receipt.get('source_sha256', '')[:12])
    if stage_detail:
        details.append('Aşamalar: ' + stage_detail)
    if candidate:
        details.append('Doğrulanmış GitHub aday taslağı: ' + candidate['url'])
    queue_stages = (['source-and-version-check'] if is_source else
                    [f'workflow-stage-{item["number"]}' for item in stage_results] or
                    ['source-check', 'tests', 'package'])
    return details, queue_stages


def build_result_summary(*, result, application_id, usage_mode, application_name, version,
                         description, lines, output_dir, artifact, operation_kind,
                         workflow_stages, preserve_titles, signing_evidence,
                         release_readiness, candidate, local_delivery_cleanup=False):
    """Return the visible result description and optional package failure reason.

    Does not write evidence, grant publication rights or modify the window.
    """
    from operation_result_summary import (result_text, append_stage_summary,
                                          automatic_result_text)
    if application_id == 'system-tools':
        summary = '\n'.join(line for line in lines if line.startswith(('[VAR]', '[EKSİK]')))
        if not summary:
            summary = 'Araç durumu alınamadı. Ayrıntılar için günlüğü büyütün.'
    elif usage_mode == 'automatic':
        summary = automatic_result_text(
            application=application_name, version=version, operation=description,
            exit_code=result, messages=lines, artifact=artifact,
            signing_evidence=signing_evidence, release_readiness=release_readiness)
    else:
        summary = result_text(result, output_dir, artifact, operation_kind, lines)
        summary = append_stage_summary(summary, lines, result, workflow_stages,
                                       preserve_titles=preserve_titles)
        if signing_evidence and signing_evidence.get('status') in {'unsupported', 'skipped'}:
            summary += '\n\nİmza: ' + str(signing_evidence.get('reason') or 'oluşturulmadı; paket imzasız adaydır.')
        elif signing_evidence and signing_evidence.get('status') == 'verified':
            summary += ('\n\nİmza ve updater manifesti bağımsız doğrulandı. '
                        'Bu sonuç Windows Authenticode imzası veya resmî yayın anlamına gelmez.')
        if release_readiness:
            from auto_release_readiness import format_report
            summary += '\n\n' + format_report(release_readiness)
    if result not in (0, 130):
        from journal_diagnostics import diagnostic_summary
        diagnostic = diagnostic_summary(lines)
        if diagnostic:
            summary += '\n\n' + diagnostic
    if result == 0 and local_delivery_cleanup:
        summary = ('GitHub aday dosyaları yeniden indirilip doğrulandı.\n'
                   'Yalnız yönetilen işin geçici kaynak kopyası temizlendi.\n'
                   'Özgün proje, derlenen paket ve doğrulama kanıtları korundu. Resmî yayın yapılmadı.')
    if result == 0 and candidate:
        summary += ('\n\nGitHub aday taslağının dosyaları yeniden indirilip doğrulandı.\n'
                    + candidate['url'] + '\nBu TEST adayıdır; imza veya resmî yayın onayı değildir.')
    reason = None
    if result not in (0, 130) and application_id == 'generic-project':
        reason = next((line.removeprefix('PAKET_HATASI=') for line in reversed(lines)
                       if line.startswith('PAKET_HATASI=')), '')
        if not reason:
            reason = next((line.strip() for line in reversed(lines) if line.strip()),
                          'Paketleme komutundan ayrıntı alınamadı.')
        summary = 'İşlemin durma nedeni: ' + reason + '\n\n' + summary
    return summary, reason


def required_project_input(application_id, lines):
    """Extract the latest unresolved, supported configuration request."""
    import json
    for line in reversed(lines):
        if line.startswith('PROJECT_INPUT_RESUMED='):
            break
        if application_id == 'generic-project' and line.startswith('PROJECT_INPUT_REQUIRED='):
            try:
                request = json.loads(line.split('=', 1)[1])
                from project_build_inputs import TEMPLATES
                if request['filename'] in TEMPLATES.values():
                    return request['filename'], tuple(request.get('fields', ()))
            except (ValueError, TypeError, KeyError):
                pass
            break
        if application_id == 'ogretmen-asistani' and 'eksik genel yapılandırma:' in line:
            return '.env.local', ()
    return None, ()
