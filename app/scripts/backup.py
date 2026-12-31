"""Private, portable SQLite + upload backup. Stop writers for a consistent full snapshot."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import sqlite3
import tarfile
import tempfile


def backup(data, archive):
    if not (data / 'db.sqlite3').is_file():
        raise ValueError('Database not found: expected DATA_DIR/db.sqlite3')
    if archive.is_relative_to(data):
        raise ValueError('Save backups outside the application data directory.')
    if archive.exists():
        raise ValueError('Archive already exists; choose a new filename.')
    archive.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(prefix='kontur-backup-', dir=archive.parent) as tmp:
        stage = Path(tmp)
        with sqlite3.connect((data / 'db.sqlite3').as_uri() + '?mode=ro', uri=True) as source:
            with sqlite3.connect(stage / 'db.sqlite3') as target:
                source.backup(target)
        for name in ('uploads', 'secret.key'):
            source = data / name
            if source.is_symlink() or (source.is_dir() and any(item.is_symlink() for item in source.rglob('*'))):
                raise ValueError('Symlinks are not supported in application data.')
            if source.is_dir():
                shutil.copytree(source, stage / name)
            elif source.is_file():
                shutil.copy2(source, stage / name)
        (stage / 'metadata.json').write_text(json.dumps({
            'format': 1, 'application': 'kontur',
            'created_at': datetime.now(timezone.utc).isoformat(),
        }) + '\n')
        temp_archive = stage / 'backup.tar.gz'
        with tarfile.open(temp_archive, 'w:gz') as bundle:
            for name in ('db.sqlite3', 'uploads', 'secret.key', 'metadata.json'):
                if (stage / name).exists():
                    bundle.add(stage / name, arcname=name)
        # Exclusive destination prevents overwriting an earlier backup accidentally.
        with archive.open('xb') as destination, temp_archive.open('rb') as source:
            shutil.copyfileobj(source, destination)
        archive.chmod(0o600)


def restore(archive, data):
    data.mkdir(parents=True, exist_ok=True, mode=0o700)
    if any(data.iterdir()):
        raise ValueError('Restore requires an EMPTY data directory. Existing data is never overwritten.')
    with tempfile.TemporaryDirectory(prefix='kontur-restore-', dir=data.parent) as tmp:
        stage = Path(tmp)
        with tarfile.open(archive, 'r:gz') as bundle:
            for item in bundle.getmembers():
                name = PurePosixPath(item.name)
                if name.is_absolute() or '..' in name.parts or not name.parts or name.parts[0] not in {'db.sqlite3', 'uploads', 'secret.key', 'metadata.json'}:
                    raise ValueError('Archive contains an unexpected path.')
                if not item.isdir() and not item.isfile():
                    raise ValueError('Archive links and special files are forbidden.')
            bundle.extractall(stage, filter='data')
        metadata = json.loads((stage / 'metadata.json').read_text())
        if metadata.get('format') != 1 or metadata.get('application') != 'kontur':
            raise ValueError('Unsupported backup format.')
        with sqlite3.connect((stage / 'db.sqlite3').as_uri() + '?mode=ro', uri=True) as connection:
            if connection.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                raise ValueError('The restored SQLite snapshot failed validation.')
        if any(data.iterdir()):
            raise ValueError('Data directory changed during restore; refusing to overwrite it.')
        for item in stage.rglob('*'):
            item.chmod(0o700 if item.is_dir() else 0o600)
        for item in stage.iterdir():
            if item.name != 'metadata.json':
                shutil.move(str(item), data / item.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['backup', 'restore'])
    parser.add_argument('data', type=Path)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--writers-stopped', action='store_true', required=True,
                        help='Confirm the app and mail worker are stopped before copying/restoring.')
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.action == 'backup':
            backup(args.data.resolve(), args.archive.resolve())
        else:
            restore(args.archive.resolve(), args.data.resolve())
    except (ValueError, OSError, sqlite3.Error, tarfile.TarError) as error:
        parser.exit(1, f'{error}\n')
    print(f'{args.action}: completed')


if __name__ == '__main__':
    main()
