import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, mock_open
from haos_diagnostic.app.simulation import archive,worker
class IdentityTests(unittest.TestCase):
    def test_consent_enroll_restart_and_replacement(self):
        with tempfile.TemporaryDirectory() as t,tempfile.TemporaryDirectory() as m,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'MIN_FREE',0),patch.object(archive,'IDENTITY_ROOT',Path(t)),patch.object(archive,'ALLOWED_MOUNT',Path(m)),patch.object(archive,'_vfat_mount',return_value=True),patch.object(archive,'_validate_mountfd',return_value=None):
            root=Path(m)/'surplus-pv-archives';root.mkdir()
            with self.assertRaises(archive.ArchiveError):archive.enroll(m)
            self.assertEqual(list(root.iterdir()),[])
            self.assertEqual(archive.enroll(m,consent=True)['status'],'ok')
            archive.check_mount(m)
            with self.assertRaises(archive.ArchiveError):archive.probe(m)
            self.assertEqual(archive.probe(m,consent=True)['status'],'ok')
            with self.assertRaises(archive.ArchiveError):archive.enroll(m,consent=True)
            name=archive.write_archive(m,b'fake',enabled=True)
            self.assertEqual(archive.read_archive(m,name,enabled=True),b'fake')
            # st_dev differs from the obsolete saved value; identity still permits access.
            (Path(t)/'inbox').mkdir();(Path(t)/'inbox'/'test.csv').write_text('fake')
            result=worker.archive_inbox(t,m,999999999);self.assertEqual(result['copied'],1)
            (root/archive.MARKER).write_text('0'*64+'\n')
            with self.assertRaises(archive.ArchiveError):archive.check_mount(m)
            with self.assertRaises(archive.ArchiveError):archive.probe(m,consent=True)
            with self.assertRaises(archive.ArchiveError):archive.write_archive(m,b'new',enabled=True)
    def test_mountinfo_requires_exact_vfat(self):
        with patch.object(archive.os,'stat'),patch('builtins.open',mock_open(read_data='31 20 8:1 / /share/spv_archive rw - vfat /dev/sda1 rw\n')):
            self.assertTrue(archive._vfat_mount(Path('/share/spv_archive')))
        for fs in ('autofs','ext4'):
            with patch.object(archive.os,'stat'),patch('builtins.open',mock_open(read_data=f'31 20 8:1 / /share/spv_archive rw - {fs} systemd-1 rw\n')):
                self.assertFalse(archive._vfat_mount(Path('/share/spv_archive')))
    def test_unsupported_rename_fails_enrollment(self):
        with tempfile.TemporaryDirectory() as t,tempfile.TemporaryDirectory() as m,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'_vfat_mount',return_value=True),patch.object(archive,'MIN_FREE',0),patch.object(archive,'IDENTITY_ROOT',Path(t)),patch.object(archive,'ALLOWED_MOUNT',Path(m)):
            folder=Path(m)/'surplus-pv-archives';folder.mkdir()
            with patch.object(archive,'_rename_noreplace',side_effect=OSError(38,'unsupported')):
                with self.assertRaises(archive.ArchiveError): archive.enroll(m,consent=True)
            self.assertEqual(list(folder.iterdir()),[]);self.assertEqual(list(Path(t).iterdir()),[])
    def test_parent_filesystem_rejected_before_creation(self):
        with tempfile.TemporaryDirectory() as m,patch.object(archive.os.path,'ismount',return_value=True),patch.object(archive,'_vfat_mount',return_value=True),patch.object(archive,'ALLOWED_MOUNT',Path(m)):
            with self.assertRaises(archive.ArchiveError):archive.prepare(m,consent=True)
            self.assertEqual(list(Path(m).iterdir()),[])
    def test_absent_and_no_local_identity(self):
        with tempfile.TemporaryDirectory() as t,tempfile.TemporaryDirectory() as m,patch.object(archive,'IDENTITY_ROOT',Path(t)),patch.object(archive,'ALLOWED_MOUNT',Path(m)),patch.object(archive,'_vfat_mount',return_value=True),patch.object(archive,'_validate_mountfd',return_value=None):
            (Path(m)/'surplus-pv-archives').mkdir()
            with patch.object(archive.os.path,'ismount',return_value=False):
                with self.assertRaises(archive.ArchiveError):archive.enroll(m,consent=True)
            with patch.object(archive.os.path,'ismount',return_value=True):
                with self.assertRaises(archive.ArchiveError):archive.check_mount(m)
            self.assertEqual(list(Path(t).iterdir()),[])
if __name__=='__main__':unittest.main()
