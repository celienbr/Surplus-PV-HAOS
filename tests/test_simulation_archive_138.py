import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from haos_diagnostic.app.simulation import archive

class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.mountfd=patch.object(archive,'_validate_mountfd',return_value=None);self.mountfd.start();self.addCleanup(self.mountfd.stop)
        self.vfat=patch.object(archive,'_vfat_mount',return_value=True);self.vfat.start();self.addCleanup(self.vfat.stop)
        self.identity=patch.object(archive,'_verify_identity',return_value=None);self.identity.start();self.addCleanup(self.identity.stop)
    def test_disabled_and_not_a_mount(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(archive.ArchiveError): archive.write_archive(t,b'abc')
            with self.assertRaises(archive.ArchiveError): archive.write_archive(t,b'abc',enabled=True)
            self.assertEqual(os.listdir(t),[])
    def test_roundtrip_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as t, patch.object(archive.os.path,'ismount',return_value=True), patch.object(archive,'MIN_FREE',0),patch.object(archive,'ALLOWED_MOUNT',Path(t)):
            (Path(t)/'surplus-pv-archives').mkdir()
            name=archive.write_archive(t,b'abc',enabled=True,quota_bytes=10000)
            self.assertEqual(archive.read_archive(t,name,enabled=True),b'abc')
            with self.assertRaises(archive.ArchiveError): archive.write_archive(t,b'abc',enabled=True,quota_bytes=10000)
            self.assertEqual(os.listdir(t),['surplus-pv-archives'])
            self.assertEqual(os.listdir(Path(t)/'surplus-pv-archives'),[name])
            p=Path(t)/'surplus-pv-archives'/name
            p.write_bytes(b'corrupt')
            with self.assertRaises(archive.ArchiveError): archive.read_archive(t,name,enabled=True)
    def test_interrupted_write_then_retry(self):
        with tempfile.TemporaryDirectory() as t, patch.object(archive.os.path,'ismount',return_value=True), patch.object(archive,'MIN_FREE',0),patch.object(archive,'ALLOWED_MOUNT',Path(t)):
            dest=Path(t)/'surplus-pv-archives';dest.mkdir()
            with patch.object(archive,'_rename_noreplace',side_effect=OSError('I/O simulated')):
                with self.assertRaises(archive.ArchiveError): archive.write_archive(t,b'abc',enabled=True)
            self.assertEqual(list(dest.iterdir()),[])
            name=archive.write_archive(t,b'abc',enabled=True)
            self.assertEqual(archive.read_archive(t,name,enabled=True),b'abc')
    def test_no_hardlinks_and_unsupported_fails_closed(self):
        with tempfile.TemporaryDirectory() as t, patch.object(archive.os.path,'ismount',return_value=True), patch.object(archive,'MIN_FREE',0),patch.object(archive,'ALLOWED_MOUNT',Path(t)):
            dest=Path(t)/'surplus-pv-archives';dest.mkdir()
            with patch.object(archive.os,'link',side_effect=AssertionError('hard link forbidden')):
                name=archive.write_archive(t,b'first',enabled=True)
            original=(dest/name).read_bytes()
            with self.assertRaises(archive.ArchiveError): archive.write_archive(t,b'first',enabled=True)
            self.assertEqual((dest/name).read_bytes(),original)
            with patch.object(archive,'_rename_noreplace',side_effect=OSError(38,'not supported')):
                with self.assertRaises(archive.ArchiveError): archive.write_archive(t,b'second',enabled=True)
            self.assertEqual(sorted(x.name for x in dest.iterdir()),[name])
    def test_destination_missing_and_symlink(self):
        with tempfile.TemporaryDirectory() as t, patch.object(archive.os.path,'ismount',return_value=True):
            with self.assertRaises(archive.ArchiveError): archive.write_archive(t,b'x',enabled=True)
            os.symlink('/tmp',Path(t)/'surplus-pv-archives')
            with self.assertRaises(archive.ArchiveError): archive.write_archive(t,b'x',enabled=True)
            with self.assertRaises(archive.ArchiveError): archive.write_archive('/',b'x',enabled=True)
    def test_limits_and_symlink(self):
        with tempfile.TemporaryDirectory() as t, patch.object(archive.os.path,'ismount',return_value=True), patch.object(archive,'MIN_FREE',0),patch.object(archive,'ALLOWED_MOUNT',Path(t)):
            (Path(t)/'surplus-pv-archives').mkdir()
            with self.assertRaises(archive.ArchiveError): archive.write_archive(t,b'x',enabled=True,quota_bytes=1)
            with self.assertRaises(archive.ArchiveError): archive.write_archive(t,b'x'*(archive.MAX_INPUT+1),enabled=True)
            self.assertEqual(os.listdir(Path(t)/'surplus-pv-archives'),[])
            os.symlink('/tmp',Path(t)/'alias')
            with self.assertRaises(archive.ArchiveError): archive.write_archive(str(Path(t)/'alias'),b'x',enabled=True)
            with self.assertRaises(archive.ArchiveError): archive.read_archive(t,'../etc/passwd',enabled=True)

if __name__=='__main__': unittest.main()
