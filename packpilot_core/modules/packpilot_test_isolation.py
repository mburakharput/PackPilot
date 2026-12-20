"""Opt-in pytest policy for Test Center's offline default, including collection."""
import ipaddress
import os
import socket
import pytest

_originals = {}


def _local(host):
    if host in (None, '', 'localhost'):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def pytest_configure(config):
    if os.environ.get('PACKPILOT_OFFLINE_TESTS') != '1':
        return
    for name in ('connect', 'connect_ex'):
        original = getattr(socket.socket, name)
        _originals[name] = original
        def connect(sock, address, _original=original):
            if isinstance(address, tuple) and not _local(address[0]):
                raise OSError('Test Merkezi: canlı ağ kapalı; sahte bağımlılık kullanın.')
            return _original(sock, address)
        setattr(socket.socket, name, connect)
    _originals['getaddrinfo'] = socket.getaddrinfo
    def getaddrinfo(host, *args, **kwargs):
        if not _local(host):
            raise OSError('Test Merkezi: canlı DNS/ağ erişimi kapalı.')
        return _originals['getaddrinfo'](host, *args, **kwargs)
    socket.getaddrinfo = getaddrinfo


def pytest_unconfigure(config):
    for name, original in list(_originals.items()):
        if name == 'getaddrinfo':
            socket.getaddrinfo = original
        else:
            setattr(socket.socket, name, original)
    _originals.clear()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.when == 'call' and report.passed and hasattr(report, 'wasxfail'):
        item.user_properties.append(('packpilot.outcome', 'xpass'))
