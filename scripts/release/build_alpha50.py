"""Deterministic installable Alpha.50 HAOS archive; no physical outputs.

Usage: python3 scripts/release/build_alpha50.py [distribution-repository-root]
"""
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
import json
import sys


VERSION = '1.0.0-alpha.50'
SOURCE_COMMIT = 'bdcc0cb94ff53136a891ae3c1cb2b172a9fdc68e'
SOURCE_TREE = '56741359f1e5eaa65da03f829df70ebc5ed5457b'
SOURCE_BASE = '522c0c38ba1fec9ba1b20ababeedcd69faaeaa3c'
PUBLIC_BASE = '26e6dfc7eb3eab1a403b2cc3762e067bb2a0f5a2'


def build(repository: Path):
    previous = json.loads((repository / 'manifest-1.0.0-alpha.49.json').read_text(encoding='utf-8'))
    addon = repository / 'haos_diagnostic'
    payload = sorted(path for path in addon.rglob('*') if path.is_file()
                     and '__pycache__' not in path.parts and path.suffix != '.pyc')
    payload = [repository / 'README.md', repository / 'repository.yaml'] + payload
    hashes = {}
    for path in payload:
        name = path.relative_to(repository).as_posix()
        hashes[name] = {'sha256': sha256(path.read_bytes()).hexdigest(),
                        'mode': '0755' if name.endswith('/run.sh') else '0644'}
    assert len(hashes) == 55, f'Unexpected HAOS payload count {len(hashes)}'

    outdir = repository / 'release-assets' / VERSION
    outdir.mkdir(parents=True, exist_ok=True)
    filename = 'SurplusPV-HAOS-1.0.0-alpha.50-MANUAL-CURVE-bdcc0cb9.zip'
    archive = outdir / filename
    with ZipFile(archive, 'w', compression=ZIP_DEFLATED, compresslevel=9) as bundle:
        for path in payload:
            name = path.relative_to(repository).as_posix()
            info = ZipInfo(name, date_time=(2026, 11, 30, 21, 30, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = (0o100755 if name.endswith('/run.sh') else 0o100644) << 16
            bundle.writestr(info, path.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9)
    digest = sha256(archive.read_bytes()).hexdigest()
    manifest = {
        'version': VERSION,
        'status': 'developed-simulated-field-validation-pending',
        'source_repository': 'celienbr/Surplus-PV',
        'source_issues': [97, 99, 100, 101],
        'source_branch': 'feat/97-night-calibration-alpha45-20261130',
        'source_pull_request': 98,
        'source_commit': SOURCE_COMMIT,
        'source_tree': SOURCE_TREE,
        'source_base': SOURCE_BASE,
        'distribution_base': PUBLIC_BASE,
        'architecture': 'aarch64',
        'slug': 'surplus_pv_diagnostic',
        'publication_authorized': False,
        'pi_installation_authorized': False,
        'haos_aarch64_validation': False,
        'visual_normal_diagnostic_validation': False,
        'independent_electrical_acceptance_evidence_received': False,
        'automatic_calibration_engine_present': False,
        'automatic_calibration_http_api_present': False,
        'automatic_calibration_ui_present': False,
        'manual_curve_config_available': True,
        'manual_curve_max_measured_w': 6500,
        'max_auto_command_w': 6000,
        'manual_curve_applied_by_upgrade': False,
        'historic_calibration_report_deleted': False,
        'watchdog_physical_cutoff_verified': False,
        'regulation_modified': False,
        'comfort_modified': False,
        'alpha44_display_modified': False,
        'tests': {
            'python_unit_and_simulated_dac': 67,
            'javascript_ui_and_static_regression': 3,
            'javascript_syntax': 'passed',
            'python_compileall': 'passed',
            'diff_check': 'passed',
            'browser_mobile_visual': 'not-executed-browser-binary-unavailable',
            'result': 'passed-simulation-not-hardware-safety-acceptance',
        },
        'scope': 'manual-measured-curve-over-6kw-remove-automatic-calibration',
        'issues_still_open': [82, 84, 85, 97, 99, 100, 101],
        'blockers': [
            'Measured 6120 W is indirect (gPlugK minus assumed 280 W base load)',
            '0 W at 4 mA is extrapolated, not measured',
            'Owner must enter and confirm the manual curve independently',
            'Exact owner Normal-mode display symptom not yet reproduced visually',
            'No independent meter measurement of real boiler power',
            'No Raspberry Pi HAOS Supervisor aarch64 installation test',
            'No physical verification that GPIO watchdog opens contactor or SSR stops',
            'B01-B10 and independent electrical compliance remain open',
        ],
        'archive': filename,
        'archive_sha256': digest,
        'file_count': len(hashes),
        'changed_from_alpha49': sorted(name for name in (set(previous['files']) | set(hashes))
                                       if previous['files'].get(name) != hashes.get(name)),
        'files': hashes,
    }
    (repository / ('manifest-' + VERSION + '.json')).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (outdir / 'SHA256SUMS').write_text(f'{digest}  {filename}\n', encoding='utf-8')
    with ZipFile(archive) as bundle:
        assert sorted(bundle.namelist()) == sorted(hashes)
        assert bundle.testzip() is None
        assert all(sha256(bundle.read(name)).hexdigest() == value['sha256']
                   for name, value in hashes.items())
    return {'archive': str(archive), 'sha256': digest,
            'file_count': len(hashes), 'changed_from_alpha49': manifest['changed_from_alpha49']}


if __name__ == '__main__':
    root = (Path(sys.argv[1]).resolve() if len(sys.argv) > 1
            else Path(__file__).resolve().parents[2])
    print(json.dumps(build(root), ensure_ascii=False))
