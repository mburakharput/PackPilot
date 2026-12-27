"""Common adapter stage contract and fail-closed delivery inventory.

Implements the shared lifecycle contract from the PackPilot roadmap:
every technology adapter progresses through the same ordered stages with
explicit application identity, version, entry point, runtime files, and
integrity-checked output inventory. Recognizing a technology or planning a
recipe never authorizes execution or counts as end-to-end acceptance.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import re
import stat
from typing import Any

from packpilot_core.adapters.registry import ADAPTER_SPECS, STATUS_BADGES
from packpilot_core.errors import AdapterError
from packpilot_core.modules.path_safety import (
    has_reparse_or_link,
    normalize_relative_parts,
    reject_reparse_path,
)

CONTRACT_SCHEMA = 'packpilot-adapter-contract-v1'

ADAPTER_STAGES: tuple[str, ...] = (
    'detect',
    'analyze',
    'prepare',
    'test',
    'build',
    'inventory',
    'package',
    'verify',
    'cleanup',
)

VALID_STAGE_STATUSES = frozenset({
    'pending',
    'running',
    'passed',
    'failed',
    'skipped',
    'cancelled',
})

_SHA256_RE = re.compile(r'^[0-9a-f]{64}$')
_APP_ID_RE = re.compile(r'^[A-Za-z0-9._-]{1,128}$')
_VERSION_RE = re.compile(r'^[0-9]+(?:\.[0-9]+){1,3}(?:-[A-Za-z0-9.-]+)?$')


def _validate_sha256(value: str, label: str = 'sha256') -> str:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise AdapterError(f'Geçersiz {label} özeti.')
    return value


def _validate_relative_path(value: str, label: str = 'dosya yolu') -> str:
    try:
        parts = normalize_relative_parts(value)
    except ValueError as exc:
        raise AdapterError(f'Güvenli olmayan {label}: {value!r}') from exc
    return '/'.join(parts)


@dataclass(frozen=True)
class AdapterTarget:
    """Immutable identity and delivery target for one adapter run."""

    app_id: str
    name: str
    version: str
    technology: str
    output_kind: str
    architecture: str | None = None
    entrypoint: str | None = None
    runtime_files: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.app_id, str) or not _APP_ID_RE.fullmatch(self.app_id):
            raise AdapterError('Sözleşmede geçerli bir app_id gerekli.')
        if not isinstance(self.name, str) or not self.name.strip() or any(ord(c) < 32 for c in self.name):
            raise AdapterError('Sözleşmede geçerli bir uygulama adı gerekli.')
        if not isinstance(self.version, str) or not _VERSION_RE.fullmatch(self.version):
            raise AdapterError('Sözleşmede geçerli bir sürüm numarası gerekli.')
        spec = ADAPTER_SPECS.get(self.technology)
        if spec is None:
            raise AdapterError(f'Kayıtlı olmayan teknoloji ailesi: {self.technology}')
        if not isinstance(self.output_kind, str) or not self.output_kind.strip():
            raise AdapterError('Sözleşmede hedef çıktı türü (output_kind) gerekli.')
        if spec.output_kinds and self.output_kind not in spec.output_kinds:
            raise AdapterError(
                f'{self.technology} için desteklenmeyen çıktı türü: {self.output_kind}'
            )
        if self.architecture is not None:
            if spec.architectures and self.architecture not in spec.architectures:
                raise AdapterError(
                    f'{self.technology} için doğrulanmamış hedef mimari: {self.architecture}'
                )
        if self.entrypoint is not None:
            _validate_relative_path(self.entrypoint, 'giriş noktası')
        for item in self.runtime_files:
            _validate_relative_path(item, 'çalışma zamanı dosyası')

    @property
    def support_status(self) -> str:
        return ADAPTER_SPECS[self.technology].support_status

    @property
    def support_badge(self) -> str:
        return STATUS_BADGES[self.support_status]

    def to_dict(self) -> dict[str, Any]:
        return {
            'schema': CONTRACT_SCHEMA,
            'app_id': self.app_id,
            'name': self.name,
            'version': self.version,
            'technology': self.technology,
            'support_status': self.support_status,
            'output_kind': self.output_kind,
            'architecture': self.architecture,
            'entrypoint': self.entrypoint,
            'runtime_files': list(self.runtime_files),
        }


@dataclass(frozen=True)
class InventoryItem:
    """Single verified file inside a delivery output inventory."""

    relative_path: str
    size: int
    sha256: str
    role: str = 'payload'  # payload | entrypoint | runtime | installer | manifest | signature

    def __post_init__(self) -> None:
        _validate_relative_path(self.relative_path, 'envanter yolu')
        if type(self.size) is not int or self.size < 0:
            raise AdapterError('Envanter dosya boyutu negatif olmayan tamsayı olmalı.')
        _validate_sha256(self.sha256, 'envanter sha256')
        if self.role not in {'payload', 'entrypoint', 'runtime', 'installer', 'manifest', 'signature'}:
            raise AdapterError(f'Geçersiz envanter rolü: {self.role}')

    def to_dict(self) -> dict[str, Any]:
        return {
            'relative_path': self.relative_path,
            'size': self.size,
            'sha256': self.sha256,
            'role': self.role,
        }


@dataclass(frozen=True)
class DeliveryInventory:
    """Fail-closed inventory of build/package outputs and runtime files."""

    items: tuple[InventoryItem, ...]
    root_sha256: str

    def __post_init__(self) -> None:
        seen: set[str] = set()
        for item in self.items:
            key = item.relative_path.casefold()
            if key in seen:
                raise AdapterError(f'Envanterde çakışan dosya yolu: {item.relative_path}')
            seen.add(key)
        _validate_sha256(self.root_sha256, 'envanter kök sha256')

    @property
    def file_count(self) -> int:
        return len(self.items)

    @property
    def total_bytes(self) -> int:
        return sum(item.size for item in self.items)

    @classmethod
    def from_directory(
        cls,
        directory: str | Path,
        *,
        entrypoint: str | None = None,
        runtime_files: tuple[str, ...] = (),
        max_files: int = 10_000,
    ) -> DeliveryInventory:
        """Scan an output directory safely (no symlinks/junctions/reparse points)."""
        root = reject_reparse_path(Path(directory).expanduser().absolute())
        if not root.is_dir():
            raise AdapterError('Çıktı envanteri için geçerli bir klasör gerekli.')
        entry_norm = _validate_relative_path(entrypoint, 'giriş noktası') if entrypoint else None
        runtime_norms = {_validate_relative_path(p, 'çalışma zamanı dosyası') for p in runtime_files}
        collected: list[InventoryItem] = []
        for current_dir, dirnames, filenames in os.walk(root, followlinks=False):
            dirnames.sort()
            filenames.sort()
            for dname in dirnames:
                dpath = Path(current_dir) / dname
                if has_reparse_or_link(dpath):
                    raise AdapterError(f'Çıktı envanterinde güvensiz bağlantı: {dpath}')
            for fname in filenames:
                fpath = Path(current_dir) / fname
                if has_reparse_or_link(fpath):
                    raise AdapterError(f'Çıktı envanterinde güvensiz bağlantı: {fpath}')
                info = fpath.lstat()
                if not stat.S_ISREG(info.st_mode):
                    raise AdapterError(f'Çıktı envanterinde desteklenmeyen dosya türü: {fpath}')
                if len(collected) >= max_files:
                    raise AdapterError('Çıktı envanteri dosya sınırı aşıldı.')
                rel_posix = fpath.relative_to(root).as_posix()
                rel_norm = _validate_relative_path(rel_posix, 'envanter yolu')
                digest = hashlib.sha256()
                with fpath.open('rb') as stream:
                    while chunk := stream.read(1024 * 1024):
                        digest.update(chunk)
                role = (
                    'entrypoint' if entry_norm and rel_norm == entry_norm
                    else 'runtime' if rel_norm in runtime_norms
                    else 'payload'
                )
                collected.append(
                    InventoryItem(
                        relative_path=rel_posix,
                        size=info.st_size,
                        sha256=digest.hexdigest(),
                        role=role,
                    )
                )
        collected.sort(key=lambda i: i.relative_path.casefold())
        root_digest = hashlib.sha256()
        root_digest.update(CONTRACT_SCHEMA.encode('ascii') + b'\0')
        for item in collected:
            root_digest.update(
                f'{item.relative_path}\0{item.size}\0{item.sha256}\0{item.role}\n'.encode('utf-8')
            )
        return cls(items=tuple(collected), root_sha256=root_digest.hexdigest())

    def missing_required(self, target: AdapterTarget) -> tuple[str, ...]:
        """Return any declared entrypoint or runtime files absent from this inventory."""
        present = {item.relative_path.casefold() for item in self.items}
        missing: list[str] = []
        if target.entrypoint and target.entrypoint.casefold() not in present:
            missing.append(target.entrypoint)
        for req in target.runtime_files:
            if req.casefold() not in present:
                missing.append(req)
        return tuple(missing)

    def to_dict(self) -> dict[str, Any]:
        return {
            'file_count': self.file_count,
            'total_bytes': self.total_bytes,
            'root_sha256': self.root_sha256,
            'items': [item.to_dict() for item in self.items],
        }


@dataclass(frozen=True)
class StageRecord:
    """Recorded outcome of one canonical adapter stage."""

    stage: str
    status: str
    detail: str = ''
    evidence_sha256: str | None = None

    def __post_init__(self) -> None:
        if self.stage not in ADAPTER_STAGES:
            raise AdapterError(f'Bilinmeyen adaptör aşaması: {self.stage}')
        if self.status not in VALID_STAGE_STATUSES:
            raise AdapterError(f'Geçersiz aşama durumu: {self.status}')
        if self.evidence_sha256 is not None:
            _validate_sha256(self.evidence_sha256, 'aşama kanıt sha256')

    def to_dict(self) -> dict[str, Any]:
        return {
            'stage': self.stage,
            'status': self.status,
            'detail': self.detail,
            'evidence_sha256': self.evidence_sha256,
        }


@dataclass
class AdapterExecutionRecord:
    """Tracks one adapter execution across all canonical stages (fail closed)."""

    target: AdapterTarget
    stages: dict[str, StageRecord] = field(
        default_factory=lambda: {
            stage: StageRecord(stage=stage, status='pending') for stage in ADAPTER_STAGES
        }
    )
    inventory: DeliveryInventory | None = None

    def record_stage(
        self,
        stage: str,
        status: str,
        *,
        detail: str = '',
        evidence_sha256: str | None = None,
    ) -> StageRecord:
        if stage not in ADAPTER_STAGES:
            raise AdapterError(f'Bilinmeyen adaptör aşaması: {stage}')
        if status == 'passed':
            index = ADAPTER_STAGES.index(stage)
            # Cleanup may run after a failure/cancel; every earlier stage must
            # have completed before marking a forward stage as passed.
            if stage != 'cleanup':
                for upstream in ADAPTER_STAGES[:index]:
                    if self.stages[upstream].status != 'passed':
                        raise AdapterError(
                            f"'{stage}' aşaması '{upstream}' geçmeden tamamlanamaz."
                        )
        record = StageRecord(
            stage=stage,
            status=status,
            detail=detail,
            evidence_sha256=evidence_sha256,
        )
        self.stages[stage] = record
        return record

    def attach_inventory(self, inventory: DeliveryInventory) -> None:
        missing = inventory.missing_required(self.target)
        if missing:
            raise AdapterError(
                'Çıktı envanterinde zorunlu dosyalar eksik: ' + ', '.join(missing)
            )
        self.inventory = inventory

    def acceptance_checklist(self) -> list[dict[str, Any]]:
        """Return the 8-item end-to-end acceptance checklist from the roadmap."""
        inv_ok = (
            self.inventory is not None
            and not self.inventory.missing_required(self.target)
            and self.stages['inventory'].status == 'passed'
        )
        checks = (
            (1, 'Teknoloji ve hedef tanıma', self.stages['detect'].status == 'passed' and self.stages['analyze'].status == 'passed'),
            (2, 'Araç zinciri ve bağımlılık hazırlığı', self.stages['prepare'].status == 'passed'),
            (3, 'Sürüm ve uygulama kimliği doğrulaması', self.stages['analyze'].status == 'passed' and bool(self.target.app_id and self.target.version)),
            (4, 'Kaynak testlerinin çalışması', self.stages['test'].status == 'passed'),
            (5, 'Gerçek derleme başarısı', self.stages['build'].status == 'passed'),
            (6, 'Çıktı ve çalışma zamanı eksiksizliği', inv_ok),
            (7, 'Paket bütünlüğü doğrulaması', self.stages['package'].status == 'passed'),
            (8, 'Hedef platform kabul testleri', self.stages['verify'].status == 'passed'),
        )
        return [{'item': num, 'label': label, 'passed': bool(ok)} for num, label, ok in checks]

    @property
    def accepted(self) -> bool:
        return (
            all(entry['passed'] for entry in self.acceptance_checklist())
            and self.stages['cleanup'].status == 'passed'
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            'schema': CONTRACT_SCHEMA,
            'target': self.target.to_dict(),
            'stages': [self.stages[s].to_dict() for s in ADAPTER_STAGES],
            'inventory': self.inventory.to_dict() if self.inventory is not None else None,
            'acceptance_checklist': self.acceptance_checklist(),
            'accepted': self.accepted,
        }
