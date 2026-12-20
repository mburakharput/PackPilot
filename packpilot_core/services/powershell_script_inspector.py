"""Safe static & PowerShell-AST parameter inspection and nested build script discovery.

Application-neutral core service shared by Expert Mode, Automatic Mode,
source_windows_recipe, project_windows_payload, and recipe previews.

Security contract:
- NEVER executes target PowerShell scripts.
- PowerShell AST mode uses strictly ``[System.Management.Automation.Language.Parser]::ParseInput``
  with script text fed via stdin (never command-line interpolation).
- Rejects symlinks, junctions, and unsafe paths when discovering nested scripts.
"""
from __future__ import annotations

import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
from typing import Any, Iterable

CANONICAL_SCRIPT_PATHS = ('installer/build-windows.ps1', 'build-windows.ps1')

_EXCLUDED_DIRS = frozenset({
    '.git', '.hg', '.svn', 'node_modules', 'target', 'dist', 'build', 'out', 'release', 'output',
    'venv', '.venv', 'env', '__pycache__', '.pytest_cache', '.mypy_cache',
    '.ruff_cache', 'tests', 'test', '__tests__', 'fixtures', 'local-state',
})

_CONVENTIONAL_SCRIPT_RE = re.compile(
    r'^(?:[^/]+/){0,4}'
    r'build(?:-[a-z0-9]+)*-windows\.ps1$',
    re.IGNORECASE,
)

# Strictly static AST extraction via PowerShell's built-in Parser.ParseInput.
# Zero execution of the inspected script.
_PS_AST_COMMAND = r"""
$ErrorActionPreference = 'Stop'
$raw = [Console]::In.ReadToEnd()
$tokens = $null
$errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseInput($raw, [ref]$tokens, [ref]$errors)
$pb = $ast.ParamBlock
$hasCmdlet = $false
$params = @()
if ($null -ne $pb) {
    foreach ($attr in $pb.Attributes) {
        if ($attr.TypeName.Name -ieq 'CmdletBinding') { $hasCmdlet = $true }
    }
    foreach ($p in $pb.Parameters) {
        $pname = $p.Name.VariablePath.UserPath
        $ptype = if ($null -ne $p.StaticType) { $p.StaticType.Name } else { '' }
        $isSwitch = ($ptype -ieq 'SwitchParameter')
        foreach ($a in $p.Attributes) {
            if ($a -is [System.Management.Automation.Language.TypeConstraintAst]) {
                $tname = $a.TypeName.Name
                if ($tname -ieq 'switch' -or $tname -ieq 'SwitchParameter') { $isSwitch = $true }
                if (-not $ptype -or $ptype -eq 'Object') { $ptype = $tname }
            }
        }
        $hasDefault = ($null -ne $p.DefaultValue)
        $defaultText = if ($hasDefault) { $p.DefaultValue.Extent.Text } else { $null }
        $params += [ordered]@{
            name = $pname
            type = $ptype
            is_switch = [bool]$isSwitch
            has_default = [bool]$hasDefault
            default_text = $defaultText
        }
    }
}
$result = [ordered]@{
    parser = 'powershell-ast'
    has_cmdlet_binding = [bool]$hasCmdlet
    parse_errors = @($errors | ForEach-Object { $_.Message })
    parameters = $params
}
$result | ConvertTo-Json -Depth 5 -Compress
""".strip()


def _strip_comments_and_bom(script_text: str) -> str:
    text = script_text.lstrip('\ufeff')
    # Remove <# ... #> block comments while preserving line count
    text = re.sub(r'<#.*?#>', '', text, flags=re.S)
    # Remove full-line # comments (including #requires directives)
    lines = []
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith('#'):
            continue
        lines.append(line)
    return '\n'.join(lines)


def _skip_balanced_brackets(text: str, pos: int) -> int:
    """Advance past a balanced [...] attribute block (handling nested parens/quotes)."""
    n = len(text)
    if pos >= n or text[pos] != '[':
        return pos
    depth = 0
    in_single = False
    in_double = False
    i = pos
    while i < n:
        ch = text[i]
        if in_single:
            if ch == "'":
                if i + 1 < n and text[i + 1] == "'":
                    i += 2
                    continue
                in_single = False
        elif in_double:
            if ch == '`' and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_double = False
        else:
            if ch == "'":
                in_single = True
            elif ch == '"':
                in_double = True
            elif ch == '[':
                depth += 1
            elif ch == ']':
                depth -= 1
                if depth == 0:
                    return i + 1
        i += 1
    return pos


def _extract_param_block_static(script_text: str) -> tuple[bool, tuple[str, ...]]:
    """Static tokenizer for PowerShell param(...) blocks supporting CmdletBinding and attributes."""
    text = _strip_comments_and_bom(script_text)
    n = len(text)
    pos = 0
    has_cmdlet_binding = False

    while pos < n:
        # Skip whitespace
        while pos < n and text[pos].isspace():
            pos += 1
        if pos >= n:
            break
        # Skip `using ...` lines
        if re.match(r'(?i)using\b', text[pos:]):
            nl = text.find('\n', pos)
            pos = n if nl < 0 else nl + 1
            continue
        # Skip leading attributes like [CmdletBinding(...)] or [OutputType(...)]
        if text[pos] == '[':
            end = _skip_balanced_brackets(text, pos)
            if end == pos:
                break
            attr_text = text[pos:end]
            if re.match(r'(?i)^\[\s*CmdletBinding\b', attr_text):
                has_cmdlet_binding = True
            pos = end
            continue
        # Match `param (`
        m = re.match(r'(?i)param\s*\(', text[pos:])
        if not m:
            return has_cmdlet_binding, ()
        offset = pos + m.end()
        depth = 1
        begin = 0
        parameters: list[str] = []
        for token in re.finditer(r"""(?m)'(?:''|[^'])*'|"(?:`.|[^"`])*"|#[^\r\n]*|[(),]""", text[offset:]):
            tok = token[0]
            if tok == '(':
                depth += 1
            elif tok == ')':
                depth -= 1
                if depth == 0:
                    chunk = text[offset + begin:offset + token.start()].strip()
                    if chunk:
                        parameters.append(chunk)
                    return has_cmdlet_binding, tuple(parameters)
            elif tok == ',' and depth == 1:
                chunk = text[offset + begin:offset + token.start()].strip()
                if chunk:
                    parameters.append(chunk)
                begin = token.end()
        return has_cmdlet_binding, ()
    return has_cmdlet_binding, ()


def _parse_single_parameter_static(raw_param: str) -> dict[str, Any] | None:
    """Parse one parameter declaration inside param(...) into structured metadata."""
    text = raw_param.strip()
    if not text:
        return None
    pos = 0
    n = len(text)
    type_hints: list[str] = []
    while pos < n:
        while pos < n and text[pos].isspace():
            pos += 1
        if pos < n and text[pos] == '[':
            end = _skip_balanced_brackets(text, pos)
            if end == pos:
                break
            attr = text[pos + 1:end - 1].strip()
            # Type constraints don't contain '(' (unlike [Parameter(...)], [ValidateSet(...)])
            if '(' not in attr and attr:
                type_hints.append(attr)
            pos = end
            continue
        break
    rest = text[pos:].strip()
    m = re.match(r'^\$([A-Za-z_][A-Za-z0-9_]*)\s*(?:=\s*(.+))?$', rest, flags=re.S)
    if not m:
        return None
    name = m.group(1)
    default_expr = m.group(2).strip() if m.group(2) is not None else None
    last_type = type_hints[-1] if type_hints else ''
    is_switch = any(t.casefold() in ('switch', 'switchparameter', 'system.management.automation.switchparameter')
                    for t in type_hints)
    return {
        'name': name,
        'type': last_type,
        'is_switch': is_switch,
        'has_default': default_expr is not None,
        'default_text': default_expr,
    }


def _inspect_via_powershell_ast(script_text: str) -> dict[str, Any] | None:
    """Use Windows PowerShell Parser.ParseInput (zero execution) when available."""
    if os.name != 'nt' or os.environ.get('PACKPILOT_DISABLE_PS_AST') == '1':
        return None
    if len(script_text) > 128 * 1024:
        return None
    powershell = shutil.which('powershell.exe') or shutil.which('pwsh.exe')
    if not powershell:
        return None
    try:
        proc = subprocess.run(
            [powershell, '-NoProfile', '-NonInteractive', '-Command', _PS_AST_COMMAND],
            input=script_text,
            text=True,
            encoding='utf-8',
            capture_output=True,
            timeout=5,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return None
        data = json.loads(proc.stdout.strip())
        if not isinstance(data, dict) or not isinstance(data.get('parameters'), list):
            return None
        # Normalize single-object PowerShell ConvertTo-Json quirk if needed
        params = [p for p in data['parameters'] if isinstance(p, dict) and isinstance(p.get('name'), str)]
        return {
            'parser': 'powershell-ast',
            'has_cmdlet_binding': bool(data.get('has_cmdlet_binding')),
            'parse_errors': list(data.get('parse_errors') or []),
            'parameters': params,
        }
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def inspect_powershell_parameters(script_text: str, *, use_powershell_ast: bool = True) -> dict[str, Any]:
    """Inspect PowerShell script parameters safely (AST preferred, static fallback).

    Never executes the script.
    """
    if use_powershell_ast:
        ast_result = _inspect_via_powershell_ast(script_text)
        if ast_result is not None and not ast_result.get('parse_errors'):
            return ast_result
    has_cmdlet, raw_params = _extract_param_block_static(script_text)
    parsed = []
    for raw in raw_params:
        item = _parse_single_parameter_static(raw)
        if item is not None:
            parsed.append(item)
    return {
        'parser': 'static-parser',
        'has_cmdlet_binding': has_cmdlet,
        'parse_errors': [],
        'parameters': parsed,
    }


def find_parameter(info: dict[str, Any], *candidate_names: str, switch_only: bool = False) -> dict[str, Any] | None:
    """Case-insensitive parameter lookup on inspection output."""
    params = info.get('parameters') or []
    for target in candidate_names:
        folded = target.casefold()
        for item in params:
            name = str(item.get('name') or '')
            if name.casefold() == folded:
                if switch_only and not item.get('is_switch'):
                    continue
                return item
    return None


def parameter_names(info: dict[str, Any]) -> list[str]:
    return [str(p['name']) for p in (info.get('parameters') or []) if p.get('name')]


def declared_version_parameter_from_info(info: dict[str, Any]) -> str | None:
    """Return exact declared Version/PackPilotTargetVersion parameter name (case-insensitive)."""
    found = find_parameter(info, 'Version', 'PackPilotTargetVersion')
    if found and not found.get('is_switch'):
        return str(found['name'])
    return None


def supports_skip_installer(info: dict[str, Any]) -> str | None:
    """Return exact declared SkipInstaller switch name if present (case-insensitive)."""
    found = find_parameter(info, 'SkipInstaller', switch_only=True)
    return str(found['name']) if found else None


def supports_skip_tests(info: dict[str, Any]) -> str | None:
    """Return exact declared SkipTests switch name if present (case-insensitive)."""
    found = find_parameter(info, 'SkipTests', switch_only=True)
    return str(found['name']) if found else None


def supports_prepare_only(info: dict[str, Any]) -> str | None:
    """Return exact declared PackPilotPrepareOnly switch name if present (case-insensitive)."""
    found = find_parameter(info, 'PackPilotPrepareOnly', switch_only=True)
    return str(found['name']) if found else None


def discover_build_script_paths(relative_paths: Iterable[str]) -> list[str]:
    """Discover conventional Windows PowerShell build scripts from relative POSIX paths.

    1. Canonical root paths ('installer/build-windows.ps1', 'build-windows.ps1') take priority.
    2. Otherwise searches safe subdirectories (e.g. packaging/build-rust-windows.ps1,
       desktop-next/packaging/build-rust-windows.ps1, scripts/build-windows.ps1).
    """
    normalized = []
    for raw in relative_paths:
        rel = str(raw).replace('\\', '/')
        if rel.startswith('./'):
            rel = rel[2:]
        if not rel or rel.startswith('/') or ':' in rel or '..' in PurePosixPath(rel).parts:
            continue
        normalized.append(rel)

    if len({p.casefold() for p in normalized}) != len(set(normalized)):
        raise ValueError('Windows derleme betiği yolları çakışıyor.')
    by_fold = {p.casefold(): p for p in normalized}
    canonical = [by_fold[c.casefold()] for c in CANONICAL_SCRIPT_PATHS if c.casefold() in by_fold]
    if canonical:
        return canonical

    nested = []
    for rel in sorted(set(normalized)):
        parts = PurePosixPath(rel).parts
        if len(parts) > 5:
            continue
        if any(part.casefold() in _EXCLUDED_DIRS for part in parts[:-1]):
            continue
        if _CONVENTIONAL_SCRIPT_RE.match(rel):
            nested.append(rel)
    return nested


def discover_build_scripts(source: Path) -> list[Path]:
    """Discover conventional Windows PowerShell build scripts on disk safely (no symlinks)."""
    from local_source_prepare import _path_has_link_component

    root = Path(source).resolve()
    canonical = [root / rel for rel in CANONICAL_SCRIPT_PATHS if (root / rel).is_file()]
    if canonical:
        return canonical

    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        rel_dir = current.relative_to(root)
        depth = len(rel_dir.parts)
        # Prune excluded directories, symlinks, and deep trees
        kept_dirs = []
        for d in sorted(dirnames):
            if d.casefold() in _EXCLUDED_DIRS or depth >= 4:
                continue
            candidate_dir = current / d
            if candidate_dir.is_symlink() or _path_has_link_component(candidate_dir):
                continue
            kept_dirs.append(d)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            if not fname.lower().endswith('.ps1'):
                continue
            rel = (rel_dir / fname).as_posix() if depth else fname
            if _CONVENTIONAL_SCRIPT_RE.match(rel):
                full = current / fname
                if full.is_file() and not full.is_symlink() and not _path_has_link_component(full):
                    found.append(rel)
    return [root / rel for rel in sorted(set(found))]
