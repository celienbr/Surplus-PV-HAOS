"""Run only on an explicitly mounted, disposable FAT image in GitHub CI."""
import os
from pathlib import Path
import tempfile
from unittest.mock import patch
from haos_diagnostic.app.simulation import archive

def main():
    mount=Path(os.environ['SPV_TEST_FAT_MOUNT']).resolve()
    assert os.path.ismount(mount) and archive._vfat_mount(mount), 'not a mounted FAT image'
    with tempfile.TemporaryDirectory() as state,patch.object(archive,'ALLOWED_MOUNT',mount),patch.object(archive,'IDENTITY_ROOT',Path(state)),patch.object(archive,'MIN_FREE',0):
        archive.prepare(mount,consent=True)
        assert archive.enroll(mount,consent=True)['status']=='ok'
        assert archive.probe(mount,consent=True)['status']=='ok'
        name=archive.write_archive(mount,b'synthetic only',enabled=True,quota_bytes=1048576)
        assert archive.read_archive(mount,name,enabled=True)==b'synthetic only'
        before=(mount/'surplus-pv-archives'/name).read_bytes()
        try: archive.write_archive(mount,b'synthetic only',enabled=True,quota_bytes=1048576)
        except archive.ArchiveError: pass
        else: raise AssertionError('existing archive overwritten')
        assert (mount/'surplus-pv-archives'/name).read_bytes()==before
        # Once the mount is unavailable the operation must fail closed.
        with patch.object(archive.os.path,'ismount',return_value=False):
            try: archive.write_archive(mount,b'second',enabled=True,quota_bytes=1048576)
            except archive.ArchiveError: pass
            else: raise AssertionError('missing mount accepted')
    print('Disposable FAT: identity, probe, rename no-replace, integrity and missing mount OK')
if __name__=='__main__':main()
