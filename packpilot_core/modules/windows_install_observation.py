"""Read-only registry inventory, never proof that a candidate was installed."""
import sys


def observe(display_name):
    if sys.platform != 'win32':
        raise RuntimeError('Windows kayıt defteri gerekli')
    import winreg
    results = []
    root = r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            try:
                with winreg.OpenKey(hive, root, 0, winreg.KEY_READ | view) as parent:
                    for index in range(winreg.QueryInfoKey(parent)[0]):
                        with winreg.OpenKey(parent, winreg.EnumKey(parent, index)) as entry:
                            def value(name):
                                try:
                                    return winreg.QueryValueEx(entry, name)[0]
                                except OSError:
                                    return ''
                            if str(value('DisplayName')).casefold() == display_name.casefold():
                                results.append({name: value(name) for name in ('DisplayName', 'DisplayVersion', 'InstallLocation', 'UninstallString')})
            except OSError:
                continue
    return {'observations': results, 'installation_tested': False, 'release_authorized': False}
