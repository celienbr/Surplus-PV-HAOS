"""Reproduce a versioned HAOS add-on archive from an explicit file manifest.

This script never installs or starts the add-on and never contacts hardware.
It refuses to overwrite a previously created artifact with different bytes.
"""
from __future__ import annotations

import argparse
from hashlib import sha1, sha256
from io import BytesIO
import json
from pathlib import Path
import re
from stat import S_IMODE
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parent.parent
TIMESTAMP = (2026, 11, 29, 10, 0, 0)


def git_blob(data: bytes) -> str:
    return sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def write_if_same_or_missing(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Refusing to overwrite differing artifact: {path}")
        return
    path.write_bytes(data)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True)
    parser.add_argument("--reference", required=True, help="Previous immutable manifest")
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--source-tree", required=True)
    parser.add_argument("--source-branch", required=True)
    parser.add_argument("--distribution-base", required=True)
    parser.add_argument("--archive-name", required=True)
    parser.add_argument("--changed", action="append", required=True,
                        help="Expected changed file relative to the reference")
    args = parser.parse_args()

    previous = json.loads((ROOT / args.reference).read_text(encoding="utf-8"))
    source_paths = sorted(previous["files"])
    if len(source_paths) != previous["file_count"]:
        raise ValueError("Previous manifest has an inconsistent file count")
    if not args.version.startswith("1.0.0-alpha."):
        raise ValueError("Unexpected candidate version")
    config_text = (ROOT / "haos_diagnostic/config.yaml").read_text(encoding="utf-8")
    if not re.search(rf'^version:\s*"{re.escape(args.version)}"\s*$', config_text, re.M):
        raise ValueError("Supervisor add-on version does not match candidate")
    if not re.search(r'^slug:\s*"surplus_pv_diagnostic"\s*$', config_text, re.M):
        raise ValueError("Add-on slug changed unexpectedly")
    if args.archive_name.split("/")[-1] != args.archive_name:
        raise ValueError("Archive must be a filename, not a path")

    recorded = {}
    changed = set()
    payloads = {}
    for relative in source_paths:
        file_path = ROOT / relative
        if file_path.is_symlink() or not file_path.is_file():
            raise ValueError(f"Missing or symbolic-link package input: {relative}")
        data = file_path.read_bytes()
        recorded[relative] = {"sha256": sha256(data).hexdigest(),
                              "mode": f"{S_IMODE(file_path.stat().st_mode):04o}"}
        payloads[relative] = data
        if recorded[relative]["sha256"] != previous["files"][relative]["sha256"]:
            changed.add(relative)
    if changed != set(args.changed):
        raise ValueError(f"Unexpected difference from reference: {sorted(changed)}")
    expected_blobs = {"haos_diagnostic/app/controller.py":
                      "7a4d53a11d14dd8385733ece9f614e54e802af84",
                      "haos_diagnostic/app/diagnostic_server.py":
                      "b695d4b8fc53cddabd743cfaf81c9ef401689d0b"}
    for path, expected in expected_blobs.items():
        if git_blob(payloads[path]) != expected:
            raise ValueError(f"Unreviewed source change in {path}")

    buffer = BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for relative in source_paths:
            entry = ZipInfo(relative, date_time=TIMESTAMP)
            entry.compress_type = ZIP_DEFLATED
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, payloads[relative], compress_type=ZIP_DEFLATED,
                             compresslevel=9)
    archive_bytes = buffer.getvalue()
    digest = sha256(archive_bytes).hexdigest()

    directory = ROOT / "release-assets" / args.version
    write_if_same_or_missing(directory / args.archive_name, archive_bytes)
    write_if_same_or_missing(directory / "SHA256SUMS",
                             f"{digest}  {args.archive_name}\n".encode())
    output_manifest = {
        "version": args.version,
        "status": "candidate-experimental-controlled-test-not-validated",
        "source_repository": "celienbr/Surplus-PV",
        "source_branch": args.source_branch,
        "source_commit": args.source_commit,
        "source_tree": args.source_tree,
        "source_base": previous["source_commit"],
        "distribution_base": args.distribution_base,
        "architecture": "aarch64",
        "slug": "surplus_pv_diagnostic",
        "publication_authorized": True,
        "pi_installation_authorized": False,
        "physical_validation": False,
        "haos_aarch64_validation": False,
        "issues_still_open": [82, 84, 85, 86],
        "blockers": [
            "Real gPlugK timing and issue #86 control oscillations not validated",
            "Issue #85 zero-minute coverage not diagnosed on the Pi",
            "HAOS Supervisor aarch64 installation, Ingress and rollback not validated",
            "No approval of energized boiler operation or electrical safety",
        ],
        "archive": args.archive_name,
        "archive_sha256": digest,
        "file_count": len(source_paths),
        "changed_from_alpha34": sorted(changed),
        "files": recorded,
    }
    manifest_bytes = (json.dumps(output_manifest, ensure_ascii=False, indent=2)
                      + "\n").encode("utf-8")
    write_if_same_or_missing(ROOT / f"manifest-{args.version}.json", manifest_bytes)
    print(json.dumps({"version": args.version, "file_count": len(source_paths),
                      "changed": sorted(changed), "archive_sha256": digest,
                      "archive_size_bytes": len(archive_bytes)}, indent=2))


if __name__ == "__main__":
    main()
