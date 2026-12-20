"""Unified 8-stage execution, state-machine, and recovery engine for PackPilot.

Shared by Expert Mode, Automatic Mode, and Release Center. Enforces stage
dependencies, evidence-bound resume after failure, external EXE signature
binding, and safe remote GitHub draft/release reconciliation after network
interruptions.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import copy
import re
from threading import RLock
from pathlib import Path
from typing import Any

from core_workflow_evidence import ROUTES, TITLES
from packpilot_core.errors import RecoveryError, ValidationError
from packpilot_core.models import ExecutionStageState
from packpilot_core.storage import locked_json_update, read_json_safe, open_stable_regular

STAGE_TITLES = dict(zip(ROUTES, TITLES))
VALID_MODES = frozenset({'expert', 'automatic', 'release_center'})
VALID_STATUSES = frozenset({'pending', 'running', 'paused', 'completed', 'skipped', 'failed', 'cancelled'})

# Explicit upstream dependencies for each of the 8 stages.
STAGE_DEPENDENCIES: dict[str, tuple[str, ...]] = {
    'expert-source': (),
    'expert-config': ('expert-source',),
    'expert-customize': ('expert-source', 'expert-config'),
    'expert-test': ('expert-source', 'expert-config', 'expert-customize'),
    'expert-build': ('expert-source', 'expert-config', 'expert-customize', 'expert-test'),
    'expert-package': ('expert-build',),
    'expert-sign': ('expert-package',),
    'expert-release': ('expert-sign',),
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _fingerprint_dict(data: dict[str, Any]) -> str:
    raw = json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    return hashlib.sha256(raw).hexdigest()


def _valid_digest(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def _file_proof(path, digest):
    if not path or not _valid_digest(digest):
        return False
    try:
        computed = hashlib.sha256()
        with open_stable_regular(path) as stream:
            while chunk := stream.read(1024 * 1024):
                computed.update(chunk)
        return computed.hexdigest() == digest
    except (OSError, ValueError, TypeError):
        return False


class UnifiedExecutionEngine:
    """Persistent, fail-closed 8-stage workflow engine shared across all 3 modes."""

    def __init__(self, state_file: str | Path | None, *, mode: str = 'expert', delivery_mode: str = 'auto'):
        if mode not in VALID_MODES:
            raise ValidationError('Geçersiz çalışma modu: ' + str(mode))
        self.state_file = Path(state_file).expanduser().absolute() if state_file is not None else None
        self._memory = {}
        self._lock = RLock()
        self.mode = mode
        self.delivery_mode = delivery_mode
        # Live UI/workflow coordination state (single source of truth for MainWindow)
        self.automatic_stages: dict[str, Any] | None = None
        self.expert_build_verified_context: Any | None = None
        self.workflow_cancel_file: Path | None = None
        if self.state_file is None or not self.state_file.is_file():
            self._init_state()

    def clear_automatic_stages(self) -> dict[str, Any] | None:
        previous = self.automatic_stages
        self.automatic_stages = None
        return previous

    def clear_cancel_file(self) -> None:
        cancel_file = self.workflow_cancel_file
        self.workflow_cancel_file = None
        if cancel_file is not None:
            try:
                Path(cancel_file).unlink(missing_ok=True)
            except OSError:
                pass

    def snapshot_ui_state(self) -> dict[str, Any]:
        return {
            'mode': self.mode,
            'delivery_mode': self.delivery_mode,
            'has_automatic_stages': self.automatic_stages is not None,
            'automatic_phase': (self.automatic_stages or {}).get('phase'),
            'has_verified_build_context': self.expert_build_verified_context is not None,
            'cancel_file_active': self.workflow_cancel_file is not None,
        }

    def _init_state(self) -> dict[str, Any]:
        initial = {
            'schema': 2,
            'mode': self.mode,
            'delivery_mode': self.delivery_mode,
            'paused': False,
            'cancelled': False,
            'fingerprints': {
                'source_sha256': None,
                'settings_sha256': None,
                'toolchain_sha256': None,
                'output_sha256': None,
            },
            'stages': {
                route: {
                    'route': route,
                    'title': STAGE_TITLES[route],
                    'status': 'pending',
                    'detail': '',
                    'duration_seconds': None,
                    'evidence_sha256': None,
                    'evidence_path': None,
                    'updated_at': _utc_now(),
                }
                for route in ROUTES
            },
            'history': [],
        }
        return self._update(lambda cur: cur or initial)

    def _update(self, fn):
        if self.state_file is None:
            with self._lock:
                self._memory = fn(copy.deepcopy(self._memory))
                return copy.deepcopy(self._memory)
        return locked_json_update(self.state_file, fn)

    def snapshot(self) -> dict[str, Any]:
        if self.state_file is None:
            with self._lock:
                data = copy.deepcopy(self._memory)
        else:
            data = read_json_safe(self.state_file, default=None)
        if not isinstance(data, dict) or data.get('schema') != 2:
            raise RecoveryError('İşlem durum kaydı bozuk veya eksik.')
        return data

    def stage_states(self) -> tuple[ExecutionStageState, ...]:
        data = self.snapshot()
        states = []
        prefix_verified = True
        for route in ROUTES:
            stage = data['stages'][route]
            status = stage['status']
            detail = stage.get('detail', '')
            digest = stage.get('evidence_sha256')
            verified = prefix_verified and self._verified(stage)
            # A persisted completion flag is only historical. Do not expose it
            # as a current green stage if its proof or an upstream proof changed.
            if status == 'completed' and not verified:
                status = 'failed' if prefix_verified else 'pending'
                detail = ('Aşama kanıtı değişmiş veya eksik.' if prefix_verified else
                          'Önceki aşamaların kanıtları yeniden doğrulanmalı.')
                digest = None
            states.append(ExecutionStageState(
                route=route, title=STAGE_TITLES[route], status=status,
                detail=detail, duration_seconds=stage.get('duration_seconds'),
                evidence_sha256=digest,
            ))
            prefix_verified = verified
        return tuple(states)

    @staticmethod
    def _verified(stage):
        return stage.get('status') == 'completed' and _file_proof(stage.get('evidence_path'), stage.get('evidence_sha256'))

    def progress_percent(self) -> int:
        data = self.snapshot()
        done = 0
        for route in ROUTES:
            if not self._verified(data['stages'][route]):
                break
            done += 1
        return int(round(done * 100 / len(ROUTES)))

    def _can_run(self, data, route):
        if data.get('schema') != 2:
            return False, 'Eski veya geçersiz işlem kaydı.'
        if data.get('cancelled') or data.get('paused'):
            return False, 'İşlem duraklatıldı veya iptal edildi.'
        for dep in ROUTES[:ROUTES.index(route)]:
            if not self._verified(data['stages'][dep]):
                return False, f'Önce "{STAGE_TITLES[dep]}" aşaması doğrulanmalı.'
        if any(data['stages'][r]['status'] == 'running' for r in ROUTES if r != route):
            return False, 'Başka bir aşama çalışıyor.'
        return True, ''

    def can_run_stage(self, route: str) -> tuple[bool, str]:
        if route not in STAGE_DEPENDENCIES:
            raise ValidationError('Bilinmeyen aşama: ' + str(route))
        return self._can_run(self.snapshot(), route)

    def record_stage(self, route: str, status: str, *, detail: str = '',
                     duration_seconds: float | None = None,
                     evidence_sha256: str | None = None,
                     evidence_path: str | Path | None = None) -> dict[str, Any]:
        if route not in STAGE_TITLES or status not in VALID_STATUSES:
            raise ValidationError('Geçersiz aşama veya durum.')
        if status == 'skipped':
            raise RecoveryError('Doğrulanmış aşama atlama sözleşmesi gerekli.')
        def update(cur):
            ok, reason = self._can_run(cur, route)
            if not ok:
                raise RecoveryError(reason)
            if status == 'completed' and not _file_proof(evidence_path, evidence_sha256):
                raise RecoveryError('Aşama için içerik özeti eşleşen gerçek kanıt dosyası gerekli.')
            for downstream in ROUTES[ROUTES.index(route)+1:]:
                cur['stages'][downstream].update(status='pending', evidence_sha256=None, evidence_path=None,
                                                  detail='Önceki aşama değişti; yeniden doğrulama gerekli.')
            cur['stages'][route].update(status=status, detail=detail, duration_seconds=duration_seconds,
                evidence_sha256=evidence_sha256 if status == 'completed' else None,
                evidence_path=str(Path(evidence_path).absolute()) if status == 'completed' else None,
                updated_at=_utc_now())
            cur.setdefault('history', []).append(dict(timestamp=_utc_now(), route=route, status=status, detail=detail))
            return cur
        return self._update(update)

    def invalidate_on_change(
        self,
        *,
        source_sha256: str | None = None,
        settings_sha256: str | None = None,
        toolchain_sha256: str | None = None,
        output_sha256: str | None = None,
    ) -> list[str]:
        """Invalidate only affected downstream stages when inputs or outputs change."""
        invalidated: list[str] = []

        def _update(cur: dict[str, Any]) -> dict[str, Any]:
            fp = cur.setdefault('fingerprints', {})
            start_index: int | None = None
            checks = (
                ('source_sha256', source_sha256, 0),     # source itself must be reverified
                ('settings_sha256', settings_sha256, 1), # invalidates test..release
                ('toolchain_sha256', toolchain_sha256, 3),
                ('output_sha256', output_sha256, 4),     # invalidates sign..release
            )
            for key, new_val, idx in checks:
                if new_val is None:
                    continue
                if not _valid_digest(new_val):
                    raise ValidationError('Geçersiz girdi SHA-256 özeti.')
                old_val = fp.get(key)
                fp[key] = new_val
                if old_val != new_val:
                    start_index = idx if start_index is None else min(start_index, idx)
            if start_index is not None:
                for route in ROUTES[start_index:]:
                    if cur['stages'][route]['status'] != 'pending':
                        cur['stages'][route]['status'] = 'pending'
                        cur['stages'][route]['evidence_sha256'] = None
                        cur['stages'][route]['evidence_path'] = None
                        cur['stages'][route]['detail'] = 'Girdi değişikliği nedeniyle yeniden doğrulama gerekli.'
                        cur['stages'][route]['updated_at'] = _utc_now()
                        invalidated.append(route)
            return cur

        self._update(_update)
        return invalidated

    def bind_identity(self, identity: dict[str, Any]) -> dict[str, Any]:
        """Pin this engine state to one job; later records for another job are refused."""
        result = {}

        def update(cur):
            result['identity'] = cur['identity'] = _merge_identity(cur.get('identity'), identity)
            return cur
        self._update(update)
        return result['identity']

    def authorize_stage(self, job, operation: str, *, trusted_key=None):
        """Single entry for every mode: control flags, job identity and evidence gate.

        The caller must already hold the managed job's operation lease.
        """
        data = self.snapshot()
        if data.get('cancelled') or data.get('paused'):
            raise RecoveryError('İşlem duraklatıldı veya iptal edildi.')
        self.bind_identity(job_identity(job))
        return require_local_evidence(job, operation, trusted_key=trusted_key)

    def pause(self) -> dict[str, Any]:
        return self._update(lambda cur: {**cur, 'paused': True})

    def resume(self) -> dict[str, Any]:
        return self._update(lambda cur: {**cur, 'paused': False})

    def cancel(self, reason: str = 'Kullanıcı tarafından durduruldu.') -> dict[str, Any]:
        def _update(cur: dict[str, Any]) -> dict[str, Any]:
            cur['cancelled'] = True
            cur['paused'] = False
            for route in ROUTES:
                if cur['stages'][route]['status'] == 'running':
                    cur['stages'][route]['status'] = 'cancelled'
                    cur['stages'][route]['detail'] = reason
            return cur

        return self._update(_update)

    def resumable_stage(self) -> str | None:
        """Return the earliest stage that failed, was cancelled, or is pending while upstream is valid."""
        data = self.snapshot()
        for route in ROUTES:
            status = data['stages'][route]['status']
            if not self._verified(data['stages'][route]):
                return route
        return None

    def record_external_exe_signature(
        self,
        *,
        artifact_path: str | Path,
        artifact_sha256: str,
        signature_verified: bool,
        signer_fingerprint: str,
        job: str | Path | None = None,
    ) -> dict[str, Any]:
        """Bind a verified external EXE signature to the shared engine's sign stage."""
        if job is not None:
            # Same identity gate as every other stage: wrong job/app/version is refused.
            self.bind_identity(check_job_consistency(job))
        if signature_verified is not True or not _valid_digest(signer_fingerprint) or not _file_proof(artifact_path, artifact_sha256):
            raise RecoveryError('Haricî EXE dosyası veya imza kanıtı geçersiz.')
        # This record does not grant publication authority. The actual signing
        # service must verify the detached signature and the managed job binding.
        # An external signature cannot synthesize source/test/build evidence.
        def update(cur):
            cur['external_signature_observation'] = dict(artifact=str(Path(artifact_path).absolute()),
                sha256=artifact_sha256, fingerprint=signer_fingerprint, updated_at=_utc_now())
            return cur
        return self._update(update)


def reconcile_interrupted_remote_release(
    *,
    expected_tag: str,
    expected_assets: dict[str, str],
    remote_releases: list[dict[str, Any]],
) -> dict[str, Any]:
    """Reconcile an interrupted GitHub draft/release with actual remote state.

    Prevents duplicate release creation after network errors by comparing
    remote tag, draft status, and asset digests against expected artifacts.
    """
    if (not expected_tag or not isinstance(remote_releases, list) or not expected_assets
            or not all(isinstance(n, str) and n and _valid_digest(v) for n, v in expected_assets.items())):
        raise ValidationError('Uzak mutabakat için geçerli etiket ve uzak yayın listesi gerekli.')
    if any(not isinstance(r, dict) or not isinstance(r.get('tag_name'), str)
           or not r['tag_name'].strip() for r in remote_releases):
        raise ValidationError('Uzak etiket listesi eksik veya bozuk.')
    matches = [rel for rel in remote_releases if str(rel.get('tag_name', '')) == expected_tag]
    if not matches:
        return {
            'status': 'not_found_remote',
            'action': 'safe_to_create_draft',
            'duplicate_risk': False,
            'missing_assets': sorted(expected_assets),
            'extra_assets': [],
            'mismatched_assets': [],
            'message': 'Uzak depoda bu etiket için taslak/yayın yok; yeni taslak güvenle oluşturulabilir.',
        }
    if len(matches) > 1:
        return {
            'status': 'ambiguous_remote',
            'action': 'manual_review_required',
            'duplicate_risk': True,
            'missing_assets': [],
            'extra_assets': [],
            'mismatched_assets': [],
            'message': 'Uzak depoda aynı etiket için birden fazla kayıt bulundu; manuel inceleme gerekli.',
        }
    rel = matches[0]
    assets = rel.get('assets')
    if not isinstance(assets, list) or any(not isinstance(a, dict) or not isinstance(a.get('name'), str) or not a['name'].strip() for a in assets):
        raise ValidationError('Uzak dosya listesi doğrulanamadı.')
    remote_assets = {str(a['name']): a for a in assets}
    if len(remote_assets) != len(assets) or not isinstance(rel.get('draft'), bool):
        raise ValidationError('Uzak taslak veya dosya kayıtları belirsiz.')
    def remote_digest(asset):
        value = asset.get('sha256')
        native = asset.get('digest')
        if 'digest' in asset and (not isinstance(native, str) or not native.startswith('sha256:')):
            return None
        if isinstance(native, str) and native.startswith('sha256:'):
            if value is not None and value != native[7:]:
                return None
            value = native[7:]
        return value if _valid_digest(value) else None
    missing = sorted(name for name in expected_assets if name not in remote_assets)
    extra = sorted(name for name in remote_assets if name not in expected_assets)
    mismatched = sorted(
        name for name, exp_sha in expected_assets.items()
        if name in remote_assets and remote_digest(remote_assets[name]) != exp_sha
    )
    is_draft = bool(rel.get('draft', False))
    if not is_draft:
        return {
            'status': 'already_published',
            'action': 'do_not_recreate',
            'duplicate_risk': True,
            'missing_assets': missing,
            'extra_assets': extra,
            'mismatched_assets': mismatched,
            'message': 'Bu etiket uzak depoda zaten yayımlanmış; yeniden yayın oluşturulamaz.',
        }
    if not missing and not extra and not mismatched:
        return {
            'status': 'draft_complete',
            'action': 'reuse_verified_draft',
            'duplicate_risk': False,
            'missing_assets': [],
            'extra_assets': [],
            'mismatched_assets': [],
            'message': 'Uzak taslak ve tüm dosyaları eksiksiz doğrulandı; yeniden oluşturmadan devam edilebilir.',
        }
    return {
        'status': 'draft_incomplete',
        'action': 'repair_existing_draft',
        'duplicate_risk': False,
        'missing_assets': missing,
        'extra_assets': extra,
        'mismatched_assets': mismatched,
        'message': 'Uzak taslak eksik veya uyumsuz dosya içeriyor; yeni taslak açmadan mevcut taslak onarılmalı.',
    }


IDENTITY_FIELDS = ('job_id', 'app_id', 'target_version', 'source_sha256', 'commit', 'architecture',
                   'build_method', 'release_repository', 'recipe_sha256', 'packaging_sha256')
_ALWAYS_BOUND = ('job_id', 'app_id', 'target_version')


def job_identity(job) -> dict[str, Any]:
    """Identity derived from the existing job ledger; no second source of truth.

    Fields an adapter has not recorded yet stay None. They may be filled later
    but a bound value can never change.
    """
    from common_job_workspace import validate, state
    path, owner = validate(job)
    steps = state(path)['steps']
    source, test = steps.get('source') or {}, steps.get('test') or {}
    receipt = (steps.get('build') or {}).get('receipt') or {}
    recipe, packaging = test.get('recipe'), receipt.get('packaging')
    return {
        'job_id': owner['id'], 'app_id': owner['app'], 'target_version': owner['version'],
        'source_sha256': source.get('source_sha256') or receipt.get('source_sha256'),
        'commit': source.get('commit') or receipt.get('source_commit'),
        'architecture': receipt.get('architecture') or receipt.get('arch'),
        'build_method': receipt.get('method') or receipt.get('kind'),
        'release_repository': receipt.get('source_repository'),
        'recipe_sha256': _fingerprint_dict(recipe) if isinstance(recipe, dict) else None,
        'packaging_sha256': _fingerprint_dict(packaging) if isinstance(packaging, dict) else None,
    }


def check_job_consistency(job) -> dict[str, Any]:
    """Reject stage records that belong to another app, version, commit or source."""
    from common_job_workspace import validate, state
    path, owner = validate(job)
    steps = state(path)['steps']
    source, test = steps.get('source') or {}, steps.get('test') or {}
    build = steps.get('build') or {}
    receipt = build.get('receipt') or {}
    if build and (receipt.get('app') != owner['app'] or receipt.get('version') != owner['version']):
        raise ValidationError('Derleme kanıtı başka uygulama veya sürüme ait.')
    commit = source.get('commit')
    if commit:
        if test and test.get('commit') != commit:
            raise ValidationError('Test kanıtı başka kaynak commit değerine ait.')
        if build and receipt.get('source_commit') not in (None, commit):
            raise ValidationError('Paket kanıtı başka kaynak commit değerine ait.')
    snapshot = source.get('source_sha256')
    if snapshot:
        for name, record in (('Test', test), ('Paket', receipt)):
            if record and record.get('source_sha256') not in (None, snapshot):
                raise ValidationError(name + ' kanıtı başka kaynak özetine ait.')
    return job_identity(path)


def _merge_identity(bound, current):
    """Identity may only gain values; a bound value never changes or disappears."""
    if any(not current.get(key) for key in _ALWAYS_BOUND):
        raise ValidationError('İş kimliği eksik.')
    merged = dict(bound or {})
    for key in IDENTITY_FIELDS:
        old, new = merged.get(key), current.get(key)
        if old is not None and new is not None and old != new:
            raise RecoveryError('İş kimliği değişti (' + key + '); durum başka işe taşınamaz.')
        if old is not None and new is None:
            raise RecoveryError('Bağlanmış iş kimliği alanı kayboldu (' + key + ').')
        if old is None:
            merged[key] = new
    return merged


def require_local_evidence(job, operation, *, trusted_key=None):
    """Re-open local proofs inside the existing operation lease; never grant publication."""
    from common_job_workspace import validate, state
    from managed_job_evidence import inspect_job
    from packpilot_core.managed_workflow import recovery_plan
    from packpilot_core.managed_lease import assert_held

    if operation not in ('build', 'sign', 'draft', 'publish'):
        raise ValueError('Bilinmeyen yönetilen işlem')
    # A paused job waits here; a cancelled one stops before any gate opens.
    from operation_control import checkpoint
    checkpoint(operation)
    path, owner = validate(job)
    assert_held(path, owner, operation=operation)
    check_job_consistency(path)
    from packpilot_core.services.security_policy import security_gate
    security_gate(path, Path(path) / 'source', operation)
    before = state(path)
    steps = before['steps']
    if owner['app'] == 'generic-project':
        raise ValueError('Genel iş için kayıtlı uygulama sözleşmesi gerekli')
    expected = ['source', 'test']
    if operation != 'build':
        expected.append('build')
    if operation in ('draft', 'publish'):
        if steps.get('build', {}).get('receipt', {}).get('kind') == 'windows':
            expected.append('sign')
    report = inspect_job(path, app=owner['app'], trusted_key=trusted_key)
    prefix = recovery_plan(report)['verified_prefix']
    assert_held(path, owner, operation=operation)
    if state(path) != before or prefix[:len(expected)] != expected:
        raise ValueError('Kaynak, test veya paket kanıtı eksik ya da değişmiş: ' + '; '.join(report['issues']))
    return tuple(expected)
