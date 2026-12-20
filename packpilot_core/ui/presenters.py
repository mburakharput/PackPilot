"""Qt-free UI presenters separating domain logic from PySide6 widgets.

Used by main.py, release_center_panel.py, recovery_panel.py, and
expert_stage_layout.py to render dynamic Turkish status, dependency previews,
recovery guidance, and security/cache/toolchain summaries.
"""
from __future__ import annotations

from typing import Any

from packpilot_core.models import ProjectGraph, SecurityReport, ToolchainProbe


def format_dependency_graph_preview(graph: ProjectGraph) -> str:
    """Render a compact, readable Turkish summary of project components and edges."""
    lines = [f'Kaynak kökü: {graph.source_root}']
    if graph.delivery_units:
        lines.append('Dağıtım birimleri: ' + ', '.join(graph.delivery_units))
    for node in graph.nodes:
        lines.append(f'• [{node.role}] {node.name} ({node.technology}) → {node.relative_path}')
    if graph.edges:
        lines.append('Bağımlılık ilişkileri:')
        for edge in graph.edges[:20]:
            kind = 'transitif' if edge.transitive else 'doğrudan'
            lines.append(f'  - {edge.source_id} --({edge.relation}, {kind})--> {edge.target_id}')
    if graph.warnings:
        lines.append('Uyarılar: ' + '; '.join(graph.warnings))
    return '\n'.join(lines)


def format_failure_recovery_hint(stage_title: str, reason: str, resume_stage: str | None) -> str:
    """Clear Turkish failure explanation and exact resumable stage."""
    parts = [f'İşlem "{stage_title}" aşamasında durdu.', f'Neden: {reason}']
    if resume_stage:
        parts.append(f'Devam edilebilecek aşama: {resume_stage} (önceki doğrulanmış kanıtlar korunur).')
    else:
        parts.append('Devam etmeden önce kaynak ve yapılandırma doğrulamasını yenileyin.')
    return '\n'.join(parts)


def format_security_summary(report: SecurityReport) -> str:
    status = 'ENGELLENDİ' if report.blocked else 'TEMİZ (yerel tarama)'
    cve_note = ('CVE taraması çevrimdışı modda çalıştırılmadı (başarılı sayılmaz).'
                if report.offline_mode and not report.cve_scan_completed
                else 'CVE/bağımlılık denetimi tamamlandı.')
    lines = [
        f'Güvenlik durumu: {status}',
        f'Bulgu sayısı: {len(report.findings)}',
        cve_note,
    ]
    if report.sbom_format:
        lines.append(f'SBOM biçimi: {report.sbom_format}')
    if report.licenses:
        lines.append('Lisanslar: ' + ', '.join(report.licenses[:10]))
    return '\n'.join(lines)


def format_toolchain_summary(probes: list[ToolchainProbe]) -> str:
    ready = sum(1 for p in probes if p.installed and p.healthy)
    missing = [p.tool for p in probes if not p.installed]
    unhealthy = [p.tool for p in probes if p.installed and not p.healthy]
    lines = [f'Sağlıklı araçlar: {ready}/{len(probes)}']
    if missing:
        lines.append('Eksik araçlar: ' + ', '.join(missing))
    if unhealthy:
        lines.append('Sağlık denetiminden geçmeyen araçlar: ' + ', '.join(unhealthy))
    return '\n'.join(lines)
