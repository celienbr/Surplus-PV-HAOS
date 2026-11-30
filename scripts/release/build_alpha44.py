"""Reproducible, local-only Home Assistant OS Alpha.44 distribution package.

Usage: python3 scripts/release/build_alpha44.py [repository-root]
No network activity, no HAOS requests, no GPIO or DAC operations.
"""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import json
import sys


VERSION = '1.0.0-alpha.44'
SOURCE_COMMIT = '6024ae51d38606e94a22e5c3f08ec18537b54014'
SOURCE_TREE = 'b48f467a6b74f466859f2eaf9ccf01e44967f152'
SOURCE_BASE = 'e53fcb02ac9aec81d7095fef32737120a5a88dc6'
PUBLIC_BASE = '7719f4fcaab69c7987ea7bf61d503aa6d7f52018'


def build(repository: Path):
    previous = json.loads((repository / 'manifest-1.0.0-alpha.43.json').read_text())
    addon_files = sorted(
        p for p in (repository / 'haos_diagnostic').rglob('*')
        if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc')
    files_to_pack = [repository / 'README.md', repository / 'repository.yaml'] + addon_files
    hashes = {}
    for path in files_to_pack:
        name = path.relative_to(repository).as_posix()
        hashes[name] = {'sha256': sha256(path.read_bytes()).hexdigest(),
                        'mode': '0755' if name.endswith('/run.sh') else '0644'}
    assert len(hashes) == 55, f'Unexpected payload file count: {len(hashes)}'

    outdir = repository / 'release-assets' / VERSION
    outdir.mkdir(parents=True, exist_ok=True)
    filename = 'SurplusPV-HAOS-1.0.0-alpha.44-JOURNEE-INDICATIVE-6024ae51.zip'
    archive = outdir / filename
    with ZipFile(archive, 'w', compression=ZIP_DEFLATED, compresslevel=9) as z:
        for path in files_to_pack:
            name = path.relative_to(repository).as_posix()
            info = ZipInfo(name, date_time=(2026, 11, 30, 11, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = (0o100755 if name.endswith('/run.sh') else 0o100644) << 16
            z.writestr(info, path.read_bytes(), compress_type=ZIP_DEFLATED,
                       compresslevel=9)

    digest = sha256(archive.read_bytes()).hexdigest()
    manifest = {
        'version': VERSION,
        'status': 'developed-simulated-field-validation-pending',
        'source_repository': 'celienbr/Surplus-PV',
        'source_branch': 'fix/85-daily-indicative-priority-alpha44-20261130',
        'source_pull_request': 96,
        'source_commit': SOURCE_COMMIT,
        'source_tree': SOURCE_TREE,
        'source_base': SOURCE_BASE,
        'distribution_base': PUBLIC_BASE,
        'architecture': 'aarch64',
        'slug': 'surplus_pv_diagnostic',
        'publication_authorized': True,
        'pi_installation_authorized': False,
        'owner_reported_alpha43_field_screenshots': True,
        'owner_confirmed_regulation_satisfactory': True,
        'owner_reported_boiler_connected_and_functioning': True,
        'owner_reported_safety_checks_completed': True,
        'independent_electrical_acceptance_evidence_received': False,
        'haos_aarch64_validation': False,
        'issues_still_open': [82, 84, 85],
        'tests': {'energy_python': 63, 'diagnostic_javascript': 2,
                  'auto_regression': 'not-rerun-unmodified-from-alpha43',
                  'javascript_syntax': 'passed', 'diff_check': 'passed',
                  'result': 'passed-simulation'},
        'scope': 'visual-daily-indicative-priority-over-strict-partial-and-wh-precision',
        'balance_acceptance_gate_modified': False,
        'regulation_modified': False,
        'output_commands_added': False,
        'power_curve_calibration_modified': False,
        'strict_complete_balance_priority': True,
        'strict_partial_balance_retained_in_diagnostic': True,
        'indicative_values_not_used_for_daily_goal_or_control': True,
        'blockers': [
            'Field screenshots 30 Nov 10:47: 11 accepted intervals but only 1.8 min, PV day 0.8 kWh',
            'Field power balance still inconsistent: PV 460 W, export 99 W, DAC estimated 657 W',
            'DAC 18.1% differential ratio does not prove boiler real power or calibration',
            'PV-to-boiler graph remains a bounded visual upper hypothesis, not attribution',
            'Alpha.44 HAOS Supervisor aarch64 installation not field verified',
            'HAOS Supervisor rollback with /data not tested by agent',
            'B01-B10 and independent electrical compliance evidence not received',
        ],
        'archive': filename,
        'archive_sha256': digest,
        'file_count': len(hashes),
        'changed_from_alpha43': sorted(k for k, v in hashes.items()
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
            'changed_from_alpha43': manifest['changed_from_alpha43']}


if __name__ == '__main__':
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
    print(json.dumps(build(root), ensure_ascii=False))
