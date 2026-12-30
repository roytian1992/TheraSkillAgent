#!/usr/bin/env python3
"""Explicit source inventory and clean export. Does not stage or push Git."""
from __future__ import annotations
import argparse
import fnmatch
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUPERVISION_PACKAGES = {
    'resources/tsa-supervision-zh-en.zip': 'd308a1d21d18f6bab75df5b7dd702a87dd464e74df726ff46ff0b7b3b11e9c34',
    'resources/tsa-supervision-bge-m3.zip': '091f0a5f6b57f1f5cffefbff2ef9ee19074c1c34d92bb0732e56b520e73472b9',
}
DEMO_PACKAGE = {'resources/tsa-simulation-demo-v2.zip': 'd810ad1ef74c86e99e0beb33696a41954cd85cbe9b942d890cb6deb6e1a492c0'}
DISTRIBUTED_PACKAGES = {**SUPERVISION_PACKAGES, **DEMO_PACKAGE}
SECRET = re.compile(r'(?:(?<![A-Za-z0-9])sk-(?:proj-)?[A-Za-z0-9_-]{24,}|gh[pousr]_[A-Za-z0-9]{30,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)')
EXCLUDED_PARTS = {'__pycache__', 'node_modules', 'dist', '.pytest_cache', '.venv', 'artifacts', 'data', 'state', 'sessions', 'memories', 'logs'}


def inventory(root=ROOT):
    config = json.loads((root / 'releases/source-allowlist.json').read_text())
    selected = set()
    for pattern in config['include']:
        selected.update(p for p in root.glob(pattern) if p.is_file())
    results = []
    for path in sorted(selected):
        relative = path.relative_to(root).as_posix()
        if any(part in EXCLUDED_PARTS for part in path.relative_to(root).parts) or relative == 'configs/theraskill/providers.local.yaml' or any(fnmatch.fnmatch(relative, pat) for pat in config['exclude']):
            continue
        if path.is_symlink():
            raise ValueError(f'symlink not permitted in source inventory: {relative}')
        data = path.read_bytes()
        checksum = hashlib.sha256(data).hexdigest()
        if relative in DISTRIBUTED_PACKAGES:
            if checksum != DISTRIBUTED_PACKAGES[relative]:
                raise ValueError(f'unexpected supervision archive: {relative}')
            expected = f'{checksum}  {path.name}\n'
            if path.with_name(path.name + '.sha256').read_text() != expected:
                raise ValueError(f'invalid supervision checksum: {relative}')
        elif len(data) > 5 * 1024 * 1024:
            raise ValueError(f'large file in source inventory: {relative}')
        elif SECRET.search(data.decode('utf-8', errors='replace')):
            raise ValueError(f'credential-shaped content in source inventory: {relative}')
        results.append({'path': relative, 'size': len(data), 'sha256': checksum})
    return {'schema_version': 'theraskill_source_inventory_v1', 'files': results, 'file_count': len(results), 'total_bytes': sum(x['size'] for x in results)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-git', action='store_true'); parser.add_argument('--export'); parser.add_argument('--manifest'); parser.add_argument('--paths', action='store_true')
    args = parser.parse_args(); report = inventory()
    if args.check_git:
        tracked = subprocess.run(['git', 'ls-files', '-z'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split('\0')
        outside = set(filter(None, tracked)) - {item['path'] for item in report['files']}
        if outside:
            raise ValueError('tracked files outside source allowlist: ' + ', '.join(sorted(outside)))
    if args.export:
        destination = Path(args.export).resolve()
        if destination.exists() and any(destination.iterdir()):
            raise ValueError('export destination must be empty')
        for item in report['files']:
            path = destination / item['path']; path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / item['path'], path)
    if args.manifest:
        path = Path(args.manifest); path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    if args.paths:
        print('\n'.join(item['path'] for item in report['files']))
    else:
        print(json.dumps({k: v for k, v in report.items() if k != 'files'}, indent=2))


if __name__ == '__main__': main()
