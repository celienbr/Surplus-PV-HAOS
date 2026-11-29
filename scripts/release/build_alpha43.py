"""Build reproducible Alpha.43 HAOS update from tracked distribution inputs.

Usage: python3 scripts/release/build_alpha43.py [repository-root]
Pure packaging: no network, Home Assistant call, or physical output.
"""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import json
import sys


VERSION = '1.0.0-alpha.43'
SOURCE_COMMIT = 'e53fcb02ac9aec81d7095fef32737120a5a88dc6'
SOURCE_TREE = 'b7a19b0cdc657d4efc34a18935fee62f8909901a'
SOURCE_BASE = 'b92abdc3e440353948f8a63f34d186e26dc4699a'
PUBLIC_BASE = '4caa6bbf3337e358ddb21223c067b48139a6456a'


def build(repository: Path):
    previous = json.loads((repository / 'manifest-1.0.0-alpha.42.json').read_text())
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
    assert len(hashes) == 55, f'Unexpected payload file count: {len(hashes)}'

    outdir = repository / 'release-assets' / VERSION
    outdir.mkdir(parents=True, exist_ok=True)
    filename = 'SurplusPV-HAOS-1.0.0-alpha.43-BARRES-INDICATIVES-e53fcb02.zip'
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
        'source_branch': 'fix/85-indicative-bars-alpha43-20261129',
        'source_pull_request': 95,
        'source_commit': SOURCE_COMMIT,
        'source_tree': SOURCE_TREE,
        'source_base': SOURCE_BASE,
        'distribution_base': PUBLIC_BASE,
        'architecture': 'aarch64',
        'slug': 'surplus_pv_diagnostic',
        'publication_authorized': True,
        'pi_installation_authorized': False,
        'owner_confirmed_alpha42_installed': True,
        'owner_confirmed_regulation_satisfactory': True,
        'owner_reported_boiler_connected_and_functioning': True,
        'owner_reported_safety_checks_completed': True,
        'independent_electrical_acceptance_evidence_received': False,
        'haos_aarch64_validation': False,
        'issues_still_open': [82, 84, 85],
        'tests': {'energy_python': 63, 'diagnostic_javascript': 2,
                  'auto_regression': 'not-rerun-unchanged-from-alpha42',
                  'javascript_syntax': 'passed', 'python_compile': 'passed',
                  'result': 'passed-simulation'},
        'scope': 'display-only-upper-hypothesis-energy-bars-from-partial-observations',
        'balance_acceptance_gate_modified': False,
        'regulation_modified': False,
        'output_commands_added': False,
        'power_curve_calibration_modified': False,
        'strict_balance_takes_priority': True,
        'indicative_values_not_used_for_daily_goal_or_control': True,
        'blockers': [
            'Alpha.42 field: 0 accepted minutes and 49/72 comfort-backup non-attribution rejections',
            'Partial request is not a delivered boiler-energy measurement',
            'Observed export is a partial integral, not a full daily meter index',
            'PV-to-boiler graph is a possible upper hypothesis, not actual allocation',
            'Alpha.43 GUI and update not yet tested on real HAOS aarch64',
            'HAOS Supervisor rollback with /data not tested in this session',
            'B01-B10 closure and independent electrical compliance evidence not received',
        ],
        'archive': filename,
        'archive_sha256': digest,
        'file_count': len(hashes),
        'changed_from_alpha42': sorted(k for k, v in hashes.items()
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
            'changed_from_alpha42': manifest['changed_from_alpha42']}


if __name__ == '__main__':
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
    print(json.dumps(build(root), ensure_ascii=False))
