"""Literal package/test-tool declarations; script bodies are never exported/run."""
from pathlib import PurePosixPath
import re

COMMANDS = {'node': ('Node.js', 'node'), 'react-scripts': ('React', 'react'),
    'next': ('Next.js', 'next'), 'vite': ('Vite', 'vite'), 'ng': ('Angular', 'angular'),
    'vue-cli-service': ('Vue', 'vue'), 'webpack': ('Webpack', 'webpack'),
    'tsc': ('TypeScript', 'typescript'), 'vitest': ('Vitest', 'js-contract'),
    'jest': ('Jest', 'js-contract'), 'playwright': ('Playwright', 'js-contract'),
    'cypress': ('Cypress', 'js-contract'), 'eslint': ('ESLint', 'js-contract')}


def inspect_js_contracts(files, get, add):
    for path in sorted(files):
        name = PurePosixPath(path).name
        if name not in ('package.json', 'jest.config.json', '.eslintrc.json'):
            continue
        document = get(path)
        if not isinstance(document, dict):
            continue
        if name == 'package.json':
            scripts = document.get('scripts')
            for key, command in list(sorted(scripts.items()))[:60] if isinstance(scripts, dict) else ():
                if (not isinstance(command, str) or len(command) > 2000
                        or not re.fullmatch(r'(?:npx\s+)?[A-Za-z0-9_./:@= -]+', command)):
                    continue
                words = command.split()
                if words[:1] == ['npx']:
                    words = words[1:]
                if not words or words[0] not in COMMANDS:
                    continue
                label, prefix = COMMANDS[words[0]]
                group = 'quality' if key in ('test', 'test:unit', 'test:e2e', 'lint', 'typecheck', 'check') else 'build' if key in ('build', 'dist', 'package') else None
                if group:
                    add(group, 'declared_script_tool', label, path, prefix + '.contract.script.' + key, 'declared')
            license_name = document.get('license')
            if isinstance(license_name, str) and re.fullmatch(r'[A-Za-z0-9().+ -]{1,100}', license_name):
                add('security', 'declared_license', license_name, path, 'node.contract.license', 'declared')
        elif name == 'jest.config.json':
            for key in ('testEnvironment', 'coverageProvider'):
                value = document.get(key)
                if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_./@-]{1,100}', value):
                    add('quality', key, value, path, 'js-contract.jest.' + key, 'declared')
            if isinstance(document.get('collectCoverage'), bool):
                add('quality', 'collectCoverage', str(document['collectCoverage']).lower(), path, 'js-contract.jest.coverage', 'declared')
        else:
            extends = document.get('extends')
            extends = [extends] if isinstance(extends, str) else extends if isinstance(extends, list) else []
            for value in extends[:30]:
                if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_./:@-]{1,140}', value) and '..' not in PurePosixPath(value).parts:
                    prefix = 'react' if value.startswith('plugin:react/') else 'vue' if value.startswith('plugin:vue/') else 'js-contract'
                    add('quality', 'eslint_extends', value, path, prefix + '.contract.eslint', 'declared')
