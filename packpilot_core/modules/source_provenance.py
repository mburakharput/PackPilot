"""Describe source proof without pretending a local snapshot is a Git commit."""
import re


def describe(receipt):
    commit = receipt.get('source_commit')
    kind, digest = receipt.get('source_kind'), receipt.get('source_sha256')
    if kind is not None or digest is not None:
        if (commit is not None or kind != 'local-snapshot' or not isinstance(digest, str)
                or not re.fullmatch(r'[0-9a-f]{64}', digest)):
            raise ValueError('Yerel kaynak özeti veya kaynak türü geçersiz/çelişkili')
        return {'kind': kind, 'sha256': digest}
    if not isinstance(commit, str) or not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise ValueError('Doğrulanmış kaynak commit veya imzalı yerel kaynak özeti gerekli')
    return {'kind': 'git-commit', 'commit': commit}
