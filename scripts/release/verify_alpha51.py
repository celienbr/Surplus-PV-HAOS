"""Offline Alpha.51 distribution verification; no HA or hardware interaction."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import json

ROOT = Path(__file__).resolve().parents[2]
VERSION = '1.0.0-alpha.51'
manifest = json.loads((ROOT / f'manifest-{VERSION}.json').read_text())
archive = ROOT / 'release-assets' / VERSION / manifest['archive']
assert sha256(archive.read_bytes()).hexdigest() == manifest['archive_sha256']
with ZipFile(archive) as z:
    assert len(z.namelist()) == len(set(z.namelist())) == manifest['file_count']
    assert set(z.namelist()) == set(manifest['files'])
    assert z.testzip() is None
    for name, meta in manifest['files'].items():
        assert sha256(z.read(name)).hexdigest() == meta['sha256'], name
        assert sha256((ROOT / name).read_bytes()).hexdigest() == meta['sha256'], name
        assert ((z.getinfo(name).external_attr >> 16) & 0o777) == int(meta['mode'], 8), name
print('Verified archive and distribution:', VERSION, manifest['file_count'], manifest['archive_sha256'])
