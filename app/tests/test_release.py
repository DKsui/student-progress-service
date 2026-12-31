"""Portable release and recoverable storage checks; no user database is touched."""
import importlib.util
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile

APP = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('backup', APP / 'scripts/backup.py')
backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backup)


class ReleaseTests(unittest.TestCase):
    def test_backup_restore_preserves_database_and_private_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = base / 'source'
            source.mkdir()
            with sqlite3.connect(source / 'db.sqlite3') as connection:
                connection.execute('CREATE TABLE sample (answer TEXT)')
                connection.execute('INSERT INTO sample VALUES (?)', ('Сохранённый ответ',))
            (source / 'uploads').mkdir()
            (source / 'uploads/file.bin').write_bytes(b'private attachment')
            (source / 'secret.key').write_text('test-only-secret')
            archive = base / 'snapshot.tar.gz'
            backup.backup(source, archive)
            self.assertEqual(archive.stat().st_mode & 0o777, 0o600)
            destination = base / 'restored'
            backup.restore(archive, destination)
            with sqlite3.connect(destination / 'db.sqlite3') as connection:
                self.assertEqual(connection.execute('SELECT answer FROM sample').fetchone()[0], 'Сохранённый ответ')
            self.assertEqual((destination / 'uploads/file.bin').read_bytes(), b'private attachment')
            self.assertEqual((destination / 'secret.key').read_text(), 'test-only-secret')
            with self.assertRaisesRegex(ValueError, 'EMPTY'):
                backup.restore(archive, destination)
            with self.assertRaisesRegex(ValueError, 'already exists'):
                backup.backup(source, archive)

    def test_restore_refuses_archive_traversal_and_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for name, symlink in [('../outside', False), ('uploads/link', True)]:
                archive = base / 'bad.tar.gz'
                with tarfile.open(archive, 'w:gz') as bundle:
                    member = tarfile.TarInfo(name)
                    if symlink:
                        member.type = tarfile.SYMTYPE
                        member.linkname = '/etc/passwd'
                    else:
                        member.size = 1
                    bundle.addfile(member, None if symlink else io.BytesIO(b'x'))
                with self.assertRaises(ValueError):
                    backup.restore(archive, base / 'restore')
            self.assertFalse((base / 'outside').exists())

    def test_release_archive_contains_build_inputs_and_no_local_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, str(APP / 'scripts/package_release.py'), '--output', tmp], check=True, capture_output=True)
            with zipfile.ZipFile(Path(tmp) / 'kontur-0.2.0-self-host.zip') as archive:
                names = archive.namelist()
                prefix = 'kontur-0.2.0/'
                for required in ['app/package-lock.json', 'app/backend/config/wsgi.py', 'app/deploy/Dockerfile', 'app/public/sw.js', 'app/deploy/.env.example']:
                    self.assertIn(prefix + required, names)
                for name in names:
                    path = Path(name)
                    self.assertFalse({'.local', '.git', 'node_modules', 'generated'}.intersection(path.parts), name)
                    self.assertNotIn(path.suffix, {'.sqlite3', '.pyc'}, name)
                    self.assertNotIn(path.name, {'secret.key', '.env', 'seed_demo.py'}, name)
            self.assertTrue((Path(tmp) / 'kontur-0.2.0-self-host.zip.sha256').is_file())

    def test_pwa_has_required_icons(self):
        manifest = json.loads((APP / 'public/manifest.webmanifest').read_text())
        self.assertEqual(manifest['start_url'], '/')
        self.assertEqual(manifest['scope'], '/')
        self.assertEqual(manifest['display'], 'standalone')
        self.assertTrue(any(icon.get('purpose') == 'maskable' for icon in manifest['icons']))
        for icon in manifest['icons']:
            self.assertTrue((APP / 'public' / icon['src'].lstrip('/')).is_file())


if __name__ == '__main__':
    unittest.main()
