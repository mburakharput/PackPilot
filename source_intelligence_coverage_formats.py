"""Supported static declaration formats, kept independent from source evidence."""

COMMON_FORMATS = {
    'identity': ('pyproject.toml [project]', 'setup.cfg [metadata]'),
    'visuals': ('source-owned image declarations',),
    'architecture': ('requirements*.txt', 'pyproject.toml', 'bounded Python AST'),
    'structure': ('pyproject.toml packaging declarations', 'MANIFEST.in'),
    'dependencies': ('requirements*.txt', 'pyproject.toml', 'setup.cfg'),
    'quality': ('pytest.ini', 'tox.ini', 'pyproject.toml [tool.pytest/ruff/mypy/coverage]'),
    'build': ('pyproject.toml [build-system]', 'setup.cfg', 'MANIFEST.in'),
    'installer': ('*.iss [Setup]', '*.nsi literal Name/OutFile', '*.wxs literal Product/Package'),
    'security': ('SECURITY.md presence', 'release manifest sha256', 'update-policy.json key_sha256'),
    'source': ('pyproject.toml [project.urls]', '.github/workflows/*.yml'),
    'release': ('release-config.json version', 'latest.json version/name/sha256'),
    'rules': ('source/field/rule citations on every observation',),
}
PYTHON_FORMATS = {
    'pyside6': ('.ui XML', '.qrc XML', 'QML/qmake literals'),
    'pyqt6': ('.ui XML', '.qrc XML', 'QML/qmake literals'),
    'pyqt5': ('.ui XML', '.qrc XML', 'QML/qmake literals'),
    'tkinter': ('bounded Python AST title/icon calls',),
    'customtkinter': ('bounded Python AST title/icon/widget calls',),
    'kivy': ('buildozer.spec', 'bounded Python AST', '.kv presence'),
    'flet': ('bounded Python AST', 'pyproject.toml [tool.flet]'),
    'wxpython': ('bounded Python AST',),
    'fastapi': ('bounded Python AST FastAPI/APIRouter/middleware',),
    'django': ('bounded Python AST settings/urls/asgi/wsgi',),
    'flask': ('bounded Python AST Flask/Blueprint/from_mapping',),
    'streamlit': ('.streamlit/config.toml', 'bounded Python AST page configuration'),
    'pyinstaller': ('.spec literal Analysis/EXE options',),
    'nuitka': ('literal nuitka-project comments',),
    'cx_freeze': ('cxfreeze.toml', 'pyproject.toml [tool.cxfreeze]', 'setup.cfg [build_exe]'),
    'briefcase': ('pyproject.toml [tool.briefcase.app]', 'briefcase.toml'),
}
JS_FORMATS = {
    'Node.js': ('package.json',),
    'Electron': ('package.json main/dependencies',),
    'Electron Builder': ('package.json build', 'electron-builder.json/yml/yaml'),
    'Electron Forge': ('package.json config.forge', 'forge.config.json/js/cjs/mjs/ts literal export'),
    'Next.js': ('next.config.js/cjs/mjs/ts literal export',),
    'React': ('package.json react-scripts', 'JSX/TSX entry file presence'),
    'Vue': ('vue.config.js/cjs/mjs/ts literal export', 'App.vue presence'),
    'Angular': ('angular.json projects/targets',),
    'Vite': ('vite.config.js/cjs/mjs/ts literal export/defineConfig',),
    'Webpack': ('webpack.config.js/cjs/mjs/ts literal export',),
    'npm': ('package.json packageManager', 'package-lock.json', 'npm-shrinkwrap.json'),
    'pnpm': ('package.json packageManager', 'pnpm-lock.yaml', 'pnpm-workspace.yaml'),
    'Yarn': ('package.json packageManager', 'yarn.lock v1/Berry metadata'),
    'TypeScript': ('tsconfig.json JSONC',),
    'Chrome/Edge eklentileri': ('manifest.json MV2/MV3',),
}
JS_COMMON = {
    'identity': ('package.json name/productName/version/author',),
    'visuals': ('existing safe relative icon paths',),
    'architecture': ('package.json dependencies/engines/main',),
    'structure': ('package.json files/workspaces',),
    'dependencies': ('package.json dependency sections',),
    'quality': ('package.json test/lint/typecheck', '.github/workflows/*.yml test-tool hints'),
    'build': ('package.json build/package/dist',),
    'installer': COMMON_FORMATS['installer'],
    'security': COMMON_FORMATS['security'],
    'source': ('package.json repository/homepage/bugs', '.github/workflows/*.yml'),
    'release': ('package.json publishConfig/private/lifecycle', 'latest.json version/name/sha256'),
    'rules': COMMON_FORMATS['rules'],
}


def details(family, technology, group, support):
    specific = support == 'partial'
    formats = PYTHON_FORMATS[technology] if family == 'python' else JS_FORMATS[technology]
    shared_formats = COMMON_FORMATS[group] if family == 'python' else JS_COMMON[group]
    if family == 'python' and technology in ('pyside6', 'pyqt6', 'pyqt5') and group == 'identity':
        shared_formats = ('bounded Python AST application name/version/organization setter literals',)
    if family == 'python' and group == 'quality' and technology in ('pyside6', 'pyqt6', 'pyqt5', 'fastapi', 'django', 'flask', 'streamlit'):
        shared_formats = ('bounded Python test-client imports', 'pytest.ini/pyproject.toml literal qt_api where applicable')
    if family == 'javascript' and technology == 'Node.js' and group == 'security':
        shared_formats = ('package.json license literal',)
    return {
        'supported_formats': list(formats if specific and group in ('architecture', 'visuals', 'build', 'installer', 'structure', 'dependencies') else shared_formats),
        'project_shared_formats': list(shared_formats),
        'unsupported_formats': ['runtime-computed expressions', 'arbitrary user plugins', 'compiled output verification'],
        'reader_scope': 'component' if specific else 'project',
        'runtime_verified': False,
    }
