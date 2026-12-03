#!/usr/bin/env python3
"""Output and package-identity helpers shared by the model runners."""
import hashlib
import json
import os
from pathlib import Path
import tempfile


def atomic_write(path, obj, *, default=None):
    """Write indent-2 JSON to a sibling temporary file and replace the target in one step."""
    payload = json.dumps(obj, indent=2, allow_nan=False, default=default) + '\n'
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, prefix='.'+path.name+'.', delete=False) as stream:
            temp = Path(stream.name)
            stream.write(payload)
        os.replace(temp, path)
    finally:
        if temp is not None: temp.unlink(missing_ok=True)


def official_package(name, version, revision, *, raw_direct_url=False):
    """Record the adopted source revision of the installed distribution used for execution."""
    import importlib.metadata
    import subprocess
    from urllib.parse import unquote, urlparse
    distribution = importlib.metadata.distribution(name)
    direct = distribution.read_text('direct_url.json')
    source = json.loads(direct) if direct else {}
    actual = source.get('vcs_info', {}).get('commit_id')
    if source.get('url', '').startswith('file:'):
        directory = Path(unquote(urlparse(source['url']).path))
        check = subprocess.run(['git', '-C', str(directory), 'rev-parse', 'HEAD'],
                               capture_output=True, text=True)
        actual = check.stdout.strip() if check.returncode == 0 else None
    if distribution.version != version or actual != revision:
        raise ValueError(f'{name} {version} at official revision {revision} is required')
    return {'package': name, 'version': distribution.version, 'source_revision': actual,
            'direct_url': direct if raw_direct_url else source}


def script_sha256(path):
    """SHA-256 of the running script, recorded in provenance."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
