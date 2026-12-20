"""Non-invasive test toolchain verification for native project test recipes.

The project determines its own language runner; PackPilot checks the actual
runtime before preparing dependencies with the package manager's own commands.
Never install system-wide compilers or run an unknown source-owned shell script.
"""
import json
import os
from pathlib import Path
import shutil


def inspect_toolchain(recipe, source, *, emit=print, which=shutil.which):
    commands = recipe.get('commands') or []
    mode = recipe.get('mode', '')
    tools = []
    for argv in commands:
        if not argv:
            raise ValueError('Boş test komutu')
        name = Path(str(argv[0])).name.casefold()
        if name in ('python', 'python.exe', 'python3', 'python3.exe') or name.startswith('python3.'):
            continue  # May be an interpreter already resolved to an absolute path.
        if Path(str(argv[0])).is_absolute():
            if not Path(str(argv[0])).is_file():
                raise RuntimeError('Test aracı bulunamadı: ' + name)
            continue
        if name in {'npm', 'npm.cmd', 'pnpm', 'pnpm.cmd', 'yarn', 'yarn.cmd',
                    'bun', 'bun.exe', 'node', 'node.exe', 'dotnet', 'mvn', 'mvn.cmd',
                    'gradle', 'gradle.bat', 'cargo', 'go', 'cmake', 'ctest', 'npx', 'npx.cmd'}:
            if name not in tools:
                tools.append(name)
            if which(str(argv[0])) is None:
                raise RuntimeError('Projenin kendi test aracı bulunamadı: ' + str(argv[0]))
        elif mode != 'project-declared-tests':
            # Other explicitly selected tools can have their own safe recipe.
            continue
    emit('TEST_TOOLCHAIN=' + json.dumps({'mode': mode, 'tools': tools,
         'environment': ('native-project' if tools else 'python-project')}, ensure_ascii=False))
    return tools
