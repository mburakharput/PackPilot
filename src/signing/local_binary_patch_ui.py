"""Shared operator-controlled local EXE verification build UI (r402).

This module never grants installation or release authorization.  The plan is
chosen explicitly and verified *before* the operator is asked to authorize a
local build.  Keep GUI policy in one place for Automatic/Expert/Publishing.
"""
from __future__ import annotations

import sys
from pathlib import Path


def build_local_binary_patch_exe(host, parent=None):
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    from binary_patch_release_bridge import read_build_plan

    parent = parent or host
    if str(host.selected_application_id() or '').casefold() != 'packpilot':
        QMessageBox.warning(parent, 'Yama EXE engellendi',
                            'Yalnızca aktif PackPilot uygulaması için yerel Yama EXE üretilebilir.')
        return False
    if getattr(host, 'thread', None) is not None:
        QMessageBox.warning(parent, 'İşlem devam ediyor',
                            'Mevcut paketleme veya yayın işlemi bitmeden Yama EXE üretilemez.')
        return False
    path, _ = QFileDialog.getOpenFileName(
        parent, 'İmzalı yerel Yama EXE üretim planını seç', str(Path.home()), 'JSON (*.json)')
    if not path:
        return False
    try:
        _, report = read_build_plan(path)
    except (ValueError, OSError, TypeError, KeyError) as exc:
        QMessageBox.warning(parent, 'Yama planı reddedildi', str(exc))
        return False
    prompt = (f"PackPilot {report['base_version']} → {report['version']}\n"
              f"Değişen dosya: {report['file_count']}\n\n"
              'Yalnızca yerel doğrulama yapan Yama EXE üretilecek. '
              'Kurulum veya GitHub yayını yapılmaz. Devam edilsin mi?')
    if QMessageBox.question(parent, 'Yerel Yama EXE üretimini onayla', prompt,
                            QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
        return False
    from secure_update import no_links
    script = no_links(Path(__file__).resolve().parents[2] / 'tools' / 'binary_patch_release_bridge.py')
    host._launch([sys.executable, str(script), 'build', '--plan', path,
                  '--confirm-local-build'],
                 'İmzalı Yama EXE · yerel üretim ve doğrulama')
    return True
