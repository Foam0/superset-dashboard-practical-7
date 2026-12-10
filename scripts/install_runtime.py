#!/usr/bin/env python3
"""Изолированная установка Superset без sudo и системного pip."""
import hashlib
import io
import json
import os
import platform
import subprocess
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = '0.11.15'

def main():
    if platform.system() != 'Linux' or platform.machine() != 'x86_64':
        raise SystemExit('Запускайте установку на учебном сервере Linux x86_64')
    os.umask(0o077)
    target = ROOT / '.runtime/bin/uv'
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        with urllib.request.urlopen(f'https://pypi.org/pypi/uv/{VERSION}/json', timeout=60) as response:
            metadata = json.load(response)
        wheel = next(item for item in metadata['urls'] if item['filename'].endswith(
            'manylinux_2_17_x86_64.manylinux2014_x86_64.whl'))
        with urllib.request.urlopen(wheel['url'], timeout=120) as response:
            content = response.read()
        if hashlib.sha256(content).hexdigest() != wheel['digests']['sha256']:
            raise RuntimeError('SHA256 uv не совпал с PyPI')
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            member = next(name for name in archive.namelist() if name.endswith('/uv'))
            target.write_bytes(archive.read(member))
        target.chmod(0o700)
    python = ROOT / '.venv/bin/python'
    if not python.exists():
        subprocess.run([str(target), 'venv', '--python', '/usr/bin/python3.12',
                        str(ROOT / '.venv')], check=True)
    subprocess.run([str(target), 'pip', 'install', '--python', str(python),
                    '-r', str(ROOT / 'runtime.lock')], check=True)
    print('PASS: изолированное окружение Superset установлено')

if __name__ == '__main__':
    main()
