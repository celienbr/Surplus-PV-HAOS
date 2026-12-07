"""Build the experimental HAOS package twice and verify every file. No network."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from stat import S_IMODE
import sys
from zipfile import ZIP_DEFLATED, ZipInfo, ZipFile

root = Path(__file__).resolve().parents[2]
prev = json.loads((root / "manifest-1.0.0-alpha.65.json").read_text())
version = "1.0.0-alpha.66"
source_sha, tree_sha = sys.argv[1:3]
base = "6eebe0e0f66ccb998165f5ccf513917d5e48f4d0"
approved = {
    "haos_diagnostic/" + f for f in ("CHANGELOG.md", "DOCS.md", "Dockerfile",
        "app/diagnostic_server.py","config.yaml","app/daily_comfort_goal.py",
        "app/interval_display_energy.py","web/home-boiler.js","web/home-summary.js",
        "web/inputs.html","web/theme.css")
}
paths = sorted(set(prev["files"]) | approved)
assert set(paths) == {"README.md", "repository.yaml"} | {
    p.relative_to(root).as_posix() for p in (root/"haos_diagnostic").rglob("*")
    if p.is_file() and p.suffix != ".pyc"
}
metadata, payload = {}, {}
for name in paths:
    p = root/name
    assert not p.is_symlink()
    payload[name] = p.read_bytes()
    metadata[name] = {"sha256": sha256(payload[name]).hexdigest(), "mode": f"{S_IMODE(p.stat().st_mode):04o}"}
changed = {n for n, meta in metadata.items() if meta != prev["files"].get(n)}
assert changed == approved, changed
cfg = payload["haos_diagnostic/config.yaml"].decode()
assert all(x in cfg for x in [f'version: "{version}"', 'slug: "surplus_pv_diagnostic"', '  - aarch64', 'ingress: true'])

def build():
    stream = BytesIO()
    with ZipFile(stream, "w") as out:
        for name in paths:
            item = ZipInfo(name, (2026, 12, 7, 17, 0, 0))
            item.create_system = 3
            item.external_attr = (0o100000 | int(metadata[name]["mode"], 8)) << 16
            out.writestr(item, payload[name], compress_type=ZIP_DEFLATED, compresslevel=9)
    return stream.getvalue()

bundle = build()
assert bundle == build()
with ZipFile(BytesIO(bundle)) as saved:
    assert saved.testzip() is None and saved.namelist() == paths
    for name in paths:
        assert sha256(saved.read(name)).hexdigest() == metadata[name]["sha256"]
        assert ((saved.getinfo(name).external_attr >> 16) & 0o777) == int(metadata[name]["mode"],8)
out = root/"release-assets"/version
out.mkdir(parents=True, exist_ok=True)
archive = f"SurplusPV-HAOS-{version}.zip"
digest = sha256(bundle).hexdigest()
manifest = dict(version=version,status="distribution expérimentale ARM64, barre unifiée PV et origine de l’énergie boiler",
    source_repository="celienbr/Surplus-PV",source_branch="release/alpha66-barre-pv",source_commit=source_sha,
    source_tree=tree_sha,distribution_base=base,architecture="aarch64",slug="surplus_pv_diagnostic",
    tested_on_haos=False,tested_on_user_pi=False,archive=archive,archive_sha256=digest,
    file_count=len(paths),distribution_changes=sorted(changed),files=metadata)
(out/archive).write_bytes(bundle)
(out/"SHA256SUMS").write_text(f"{digest}  {archive}\n")
(root/f"manifest-{version}.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")
print(digest, len(paths), len(bundle))
