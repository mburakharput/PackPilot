"""Resolve dependencies with the delivered Node executable, without starting the app."""
from pathlib import Path

RESOLVE_PROGRAM = r"""
const fs = require('node:fs');
const path = require('node:path');
const {createRequire} = require('node:module');
const root = fs.realpathSync(process.argv[1]);
const entry = path.join(root, 'server.js');
const req = createRequire(entry);
const modules = ['next/package.json', 'next', 'next/dist/server/lib/start-server', 'react', 'react-dom'];
for (const name of modules) {
  const resolved = fs.realpathSync(req.resolve(name));
  const relative = path.relative(root, resolved);
  if (relative === '..' || relative.startsWith('..' + path.sep) || path.isAbsolute(relative)) {
    throw new Error('Runtime module resolves outside delivery: ' + name);
  }
}
console.log('NEXT_RUNTIME_RESOLUTION_VERIFIED=' + modules.length);
"""


def verify_next_resolution(node, server, *, runner, cwd, env):
    server = Path(server)
    if not (server/'server.js').is_file():
        raise ValueError('Teslim edilecek Next sunucu girişi eksik.')
    runner([str(node), '-e', RESOLVE_PROGRAM, str(server)], cwd, env=env)
    return {'dependency_resolution_verified': True, 'resolved_module_count': 5,
            'launch_tested': False}
