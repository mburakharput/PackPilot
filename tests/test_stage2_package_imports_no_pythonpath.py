import os
import subprocess
import sys
from pathlib import Path


def test_core_services_adapters_and_build_entrypoint_import_without_pythonpath():
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ)
    env.pop('PYTHONPATH', None)
    code = r'''
import importlib, pkgutil
import packpilot_core.services as services
import packpilot_core.adapters as adapters
import generic_exe
for package in (services, adapters):
    for item in pkgutil.iter_modules(package.__path__):
        importlib.import_module(f"{package.__name__}.{item.name}")
from packpilot_core.services.sdk_requirements import resolve_project_toolchains
from packpilot_core.services.build_distribution_cache import DistributionCache
from packpilot_core.services.toolchain_center import probe_tool
assert callable(resolve_project_toolchains)
assert callable(DistributionCache)
assert callable(probe_tool)
'''
    result = subprocess.run([sys.executable, '-c', code], cwd=root, env=env,
                            capture_output=True, text=True, timeout=30, shell=False)
    assert result.returncode == 0, result.stdout + '\n' + result.stderr
