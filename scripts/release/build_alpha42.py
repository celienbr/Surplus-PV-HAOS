"""Build reproducible Alpha.42 Home Assistant OS update from tracked inputs.

Usage: python3 scripts/release/build_alpha42.py [repository-root]
No physical outputs, Home Assistant requests, or external network calls.
"""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import json
import sys


VERSION = '1.0.0-alpha.42'
SOURCE_COMMIT = 'b92abdc3e440353948f8a63f34d186e26dc4699a'
SOURCE_TREE = '2210199577e41132e826d2d63038570abb245cb9'
SOURCE_BASE = '53bf8d801df7560e82dfe85815f62b3bd3fdee21'
PUBLIC_BASE = '9725bd03b300083f79eeae386aeec564e6cf2d93'


def build(repository: Path):
    previous = json.loads((repository / 'manifest-1.0.0-alpha.41.json').read_text())
    addon_files = sorted(
        p for p in (repository / 'haos_diagnostic').rglob('*')
        if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc')
    files_to_pack = [repository / 'README.md', repository / 'repository.yaml'] + addon_files
    hashes = {}
    for path in files_to_pack:
        name = path.relative_to(repository).as_posix()
        hashes[name] = {
            'sha256': sha256(path.read_bytes()).hexdigest(),
            'mode': '0755' if name.endswith('/run.sh') else '0644'}
    assert len(hashes) == 54, f'Unexpected payload file count: {len(hashes)}'

    outdir = repository / 'release-assets' / VERSION
    outdir.mkdir(parents=True, exist_ok=True)
    filename = 'SurplusPV-HAOS-1.0.0-alpha.42-DIFFERENTIEL-PASSIF-b92abdc3.zip'
    archive = outdir / filename
    with ZipFile(archive, 'w', compression=ZIP_DEFLATED, compresslevel=9) as z:
        for path in files_to_pack:
            name = path.relative_to(repository).as_posix()
            info = ZipInfo(name, date_time=(2026, 11, 29, 15, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = (0o100755 if name.endswith('/run.sh') else 0o100644) << 16
            z.writestr(info, path.read_bytes(), compress_type=ZIP_DEFLATED,
                       compresslevel=9)

    digest = sha256(archive.read_bytes()).hexdigest()
    manifest = {
        'version': VERSION,
        'status': 'developed-simulated-field-validation-pending',
        'source_repository': 'celienbr/Surplus-PV',
        'source_branch': 'fix/85-power-differential-alpha42-20261129',
        'source_pull_request': 94,
        'source_commit': SOURCE_COMMIT,
        'source_tree': SOURCE_TREE,
        'source_base': SOURCE_BASE,
        'distribution_base': PUBLIC_BASE,
        'architecture': 'aarch64',
        'slug': 'surplus_pv_diagnostic',
        'publication_authorized': True,
        'pi_installation_authorized': False,
        'owner_confirmed_alpha41_installed': True,
        'owner_confirmed_regulation_satisfactory': True,
        'owner_reported_boiler_connected_and_functioning': True,
        'owner_reported_safety_checks_completed': True,
        'independent_electrical_acceptance_evidence_received': False,
        'haos_aarch64_validation': False,
        'issues_still_open': [82, 84, 85],
        'tests': {'energy_python': 53, 'auto_regression': 30,
                  'diagnostic_javascript': 1, 'result': 'passed-simulation'},
        'scope': 'read-only-dac-vs-measured-house-load-differential-estimate',
        'balance_acceptance_gate_modified': False,
        'regulation_modified': False,
        'output_commands_added': False,
        'power_curve_calibration_modified': False,
        'blockers': [
            'Alpha.41 field reports PV 690W, Pi 0W, Po 118W, DAC estimated boiler 787W; other load -215W',
            'Differential estimate cannot isolate boiler from other changing household loads',
            'Alpha.42 two-plateau diagnostic not yet verified on real HAOS',
            'HAOS Supervisor aarch64 update and rollback not tested in this session',
            'Independent evidence for B01-B10 closure / electrical compliance not received',
        ],
        'archive': filename,
        'archive_sha256': digest,
        'file_count': len(hashes),
        'changed_from_alpha41': sorted(k for k, v in hashes.items()
                                       if previous['files'].get(k) != v),
        'files': hashes,
    }
    (repository / ('manifest-' + VERSION + '.json')).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (outdir / 'SHA256SUMS').write_text(
        f'{digest}  {filename}\n', encoding='utf-8')
    with ZipFile(archive) as z:
        assert sorted(z.namelist()) == sorted(hashes)
        assert all(sha256(z.read(k)).hexdigest() == v['sha256']
                   for k, v in hashes.items())
        assert z.testzip() is None
    return {'archive': str(archive), 'sha256': digest,
            'file_count': len(hashes),
            'changed_from_alpha41': manifest['changed_from_alpha41']}


if __name__ == '__main__':
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
    print(json.dumps(build(root), ensure_ascii=False))
