"""Read-only Windows WebView2 Runtime detection shared by build and SDK probes."""
from __future__ import annotations

import os

WEBVIEW2_GUID = '{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'


def check_webview2_runtime() -> dict:
    """Inspect the documented EdgeUpdate client registry locations; never install."""
    if os.name != 'nt':
        return {'available': False, 'version': None, 'checked': False,
                'message': 'WebView2 Runtime denetimi yalnızca Windows ortamında yapılabilir.'}
    try:
        import winreg
    except ImportError:
        return {'available': False, 'version': None, 'checked': False,
                'message': 'Windows kayıt defteri modülü kullanılamadı; WebView2 Runtime durumu doğrulanamadı.'}
    locations = (
        (winreg.HKEY_LOCAL_MACHINE, rf'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_GUID}'),
        (winreg.HKEY_LOCAL_MACHINE, rf'SOFTWARE\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_GUID}'),
        (winreg.HKEY_CURRENT_USER, rf'Software\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_GUID}'),
    )
    for hive, subkey in locations:
        try:
            with winreg.OpenKey(hive, subkey) as key:
                version, _ = winreg.QueryValueEx(key, 'pv')
                if isinstance(version, str) and version.strip() and version.strip() != '0.0.0.0':
                    value = version.strip()
                    return {'available': True, 'version': value, 'checked': True,
                            'message': f'Microsoft Edge WebView2 Runtime kurulu (sürüm {value}).'}
        except OSError:
            continue
    return {'available': False, 'version': None, 'checked': True,
            'message': ('Microsoft Edge WebView2 Runtime bu sistemde algılanmadı. '
                        'Tauri uygulaması hedef Windows makinelerinde WebView2 Runtime gerektirir.')}
