"""Deterministic Alpha.48 HAOS archive; no physical outputs.

Usage: python3 scripts/release/build_alpha48.py [distribution-repository-root]
"""
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
import json
import sys


VERSION = '1.0.0-alpha.48'
SOURCE_COMMIT = 'ad890e4fcd5c44da6b11e6692b792a8f03d0d626'
SOURCE_TREE = 'c6bf6d8254aa54182d05ee624f7aa3f5aab3d76a'
SOURCE_BASE = '16538b058a2293836b3e3cb5ce9e9947d73c28bd'
PUBLIC_BASE = 'ff5004ae4d730d145b17b8263b1b13cbd8d2e35b'


def build(repository: Path):
    previous = json.loads((repository / 'manifest-1.0.0-alpha.47.json').read_text(encoding='utf-8'))
    addon = repository / 'haos_diagnostic'
    payload = sorted(path for path in addon.rglob('*') if path.is_file()
                     and '__pycache__' not in path.parts and path.suffix != '.pyc')
    payload = [repository / 'README.md', repository / 'repository.yaml'] + payload
    hashes = {}
    for path in payload:
        name = path.relative_to(repository).as_posix()
        hashes[name] = {'sha256': sha256(path.read_bytes()).hexdigest(),
                        'mode': '0755' if name.endswith('/run.sh') else '0644'}
    assert len(hashes) == 57, f'Unexpected HAOS payload count {len(hashes)}'

    outdir = repository / 'release-assets' / VERSION
    outdir.mkdir(parents=True, exist_ok=True)
    filename = 'SurplusPV-HAOS-1.0.0-alpha.48-GPLUGK-INTERFACE-ad890e4f.zip'
    archive = outdir / filename
    with ZipFile(archive, 'w', compression=ZIP_DEFLATED, compresslevel=9) as bundle:
        for path in payload:
            name = path.relative_to(repository).as_posix()
            info = ZipInfo(name, date_time=(2026, 11, 30, 17, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = (0o100755 if name.endswith('/run.sh') else 0o100644) << 16
            bundle.writestr(info, path.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9)
    digest = sha256(archive.read_bytes()).hexdigest()
    manifest = {
        'version': VERSION,
        'status': 'developed-simulated-field-visual-validation-pending',
        'source_repository': 'celienbr/Surplus-PV',
        'source_issues': [97, 99],
        'source_branch': 'feat/97-night-calibration-alpha45-20261130',
        'source_pull_request': 98,
        'source_commit': SOURCE_COMMIT,
        'source_tree': SOURCE_TREE,
        'source_base': SOURCE_BASE,
        'distribution_base': PUBLIC_BASE,
        'architecture': 'aarch64',
        'slug': 'surplus_pv_diagnostic',
        'publication_authorized': True,
        'pi_installation_authorized': False,
        'haos_aarch64_validation': False,
        'visual_normal_diagnostic_validation': False,
        'independent_electrical_acceptance_evidence_received': False,
        'owner_confirmed_night_no_solar': True,
        'calibration_time_window_restricted': False,
        'calibration_solarman_required': False,
        'calibration_zero_pv_software_verified': False,
        'calibration_import_gplugk_required': True,
        'calibration_po_zero_required': True,
        'night_calibration_explicit_start_required': True,
        'night_calibration_auto_resume': False,
        'night_calibration_proposal_auto_applied': False,
        'night_calibration_real_power_measured': False,
        'night_calibration_hardware_actuated_by_agent': False,
        'watchdog_permit_revoked_after_session': True,
        'watchdog_physical_cutoff_verified': False,
        'regulation_modified': False,
        'comfort_modified': False,
        'alpha44_display_modified': False,
        'tests': {
            'python_unit_and_simulated_dac': 79,
            'javascript_ui_and_static_regression': 3,
            'javascript_syntax': 'passed',
            'python_compileall': 'passed',
            'diff_check': 'passed',
            'browser_mobile_visual': 'not-executed-browser-binary-unavailable',
            'result': 'passed-simulation-not-hardware-safety-acceptance',
        },
        'scope': 'gplugk-only-operator-confirmed-calibration-and-embedded-view-sync',
        'issues_still_open': [82, 84, 85, 97, 99],
        'blockers': [
            'Owner-declared absence of solar generation not checked by software',
            'Unstable background load or PV may bias indirect boiler estimate',
            'Exact owner Normal-mode display symptom not yet reproduced visually',
            'No independent meter measurement of real boiler power',
            'No Raspberry Pi HAOS Supervisor aarch64 installation test',
            'No physical verification that GPIO watchdog opens contactor or SSR stops',
            '0 W at 4 mA proposal point is extrapolated, not measured',
            'B01-B10 and independent electrical compliance remain open',
        ],
        'archive': filename,
        'archive_sha256': digest,
        'file_count': len(hashes),
        'changed_from_alpha47': sorted(name for name, item in hashes.items()
                                       if previous['files'].get(name) != item),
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
            'file_count': len(hashes), 'changed_from_alpha47': manifest['changed_from_alpha47']}


if __name__ == '__main__':
    root = (Path(sys.argv[1]).resolve() if len(sys.argv) > 1
            else Path(__file__).resolve().parents[2])
    print(json.dumps(build(root), ensure_ascii=False))
