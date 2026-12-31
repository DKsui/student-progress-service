"""Build a clean source release, with no database, uploads, credentials or demo fixtures."""
import argparse
import hashlib
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[2]
DIRECTORIES = ['src', 'tests', 'data', 'app/src', 'app/public', 'app/backend', 'app/scripts', 'app/deploy', 'app/docs']
FILES = ['README.md', 'LICENSE', '.gitignore', '.dockerignore', 'app/README.md',
         'app/package.json', 'app/package-lock.json', 'app/tsconfig.json', 'app/vite.config.ts', 'app/index.html']
EXCLUDE_PARTS = {'.local', '__pycache__', 'generated', '.runtime', 'node_modules', '.git', 'test-results', 'playwright-report', '.screenshots'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', default='0.2.0')
    parser.add_argument('--output', type=Path, default=ROOT / 'release')
    args = parser.parse_args()
    if not all(char.isdigit() or char in '.-' for char in args.version):
        parser.error('Version may contain only digits, dots and hyphens.')
    args.output.mkdir(parents=True, exist_ok=True)
    archive = args.output / f'kontur-{args.version}-self-host.zip'
    candidates = [ROOT / file for file in FILES]
    for folder in DIRECTORIES:
        candidates.extend((ROOT / folder).rglob('*'))
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(set(candidates)):
            if not path.is_file() or path.is_symlink():
                continue
            relative = path.relative_to(ROOT)
            if EXCLUDE_PARTS.intersection(relative.parts) or path.suffix in {'.pyc', '.sqlite3', '.log'}:
                continue
            if path.name.startswith('.env') and path.name != '.env.example':
                continue
            if path.name in {'secret.key', 'generate_data.py', 'seed_demo.py'}:
                continue
            if relative.parts[:2] == ('app', 'docs') and path.suffix != '.md':
                continue
            bundle.write(path, f'kontur-{args.version}/{relative}')
    with archive.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    archive.with_suffix('.zip.sha256').write_text(f'{digest}  {archive.name}\n')
    print(archive)


if __name__ == '__main__':
    main()
