"""One-time copy of the recorded Drive tree. Never changes or deletes Drive files."""
import concurrent.futures
import argparse
import hashlib
import json
import pathlib
import shutil
import subprocess
import time
import urllib.request
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST = ROOT / '_migration/drive-manifest.json'
REPORT = ROOT / '_migration/import-report.json'


def destination(item):
    relative = pathlib.PurePosixPath(item['path'])
    if relative.is_absolute() or '..' in relative.parts or relative.parts[0] in {'.git', '.github', 'scripts'}:
        raise ValueError('Unsafe import path')
    path = ROOT.joinpath(*relative.parts)
    if relative.as_posix() == 'README.md':
        path = ROOT / 'docs/DRIVE_README.md'
    if item['mimeType'] == 'application/vnd.google-apps.document':
        path = path.with_name(path.name + '.docx')
    return path


def transfer(item):
    import gdown
    path = destination(item)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + '.part')
    for attempt in range(4):
        try:
            if item['mimeType'] == 'application/vnd.google-apps.document':
                with urllib.request.urlopen('https://docs.google.com/document/d/' + item['id'] + '/export?format=docx', timeout=120) as response, part.open('wb') as target:
                    shutil.copyfileobj(response, target)
                with zipfile.ZipFile(part) as docx:
                    if 'word/document.xml' not in docx.namelist():
                        raise ValueError('Drive did not return a valid Word document')
            else:
                result = gdown.download(id=item['id'], output=str(part), quiet=True, use_cookies=False)
                if not result:
                    raise RuntimeError('Drive did not return a file')
                expected = item.get('sizeBytes')
                if expected is not None and part.stat().st_size != expected:
                    raise ValueError('Downloaded size differs from Drive metadata')
            if not part.stat().st_size:
                raise ValueError('Empty download')
            part.replace(path)
            digest = hashlib.file_digest(path.open('rb'), 'sha256').hexdigest()
            return {'id': item['id'], 'path': path.relative_to(ROOT).as_posix(), 'sizeBytes': path.stat().st_size, 'sha256': digest, 'repairVersion': item.get('repairVersion')}
        except Exception:
            part.unlink(missing_ok=True)
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)


def main(checkpoint_every=0):
    import requests
    original_request = requests.sessions.Session.request
    def bounded_request(session, method, url, **kwargs):
        if kwargs.get('timeout') is None:
            kwargs['timeout'] = (30, 120)
        return original_request(session, method, url, **kwargs)
    # gdown creates its own sessions; bound connection and read inactivity
    # while allowing large downloads to continue as long as data arrives.
    requests.sessions.Session.request = bounded_request
    manifest = json.loads(MANIFEST.read_text())
    previous = json.loads(REPORT.read_text()) if REPORT.exists() else {'files': []}
    done = {x['id']: x for x in previous['files']}
    pending = [x for x in manifest['files'] if x['id'] not in done or done[x['id']].get('repairVersion') != x.get('repairVersion') or done[x['id']]['path'] != destination(x).relative_to(ROOT).as_posix()]
    errors = []
    def save_report(complete=False, push=False):
        report = {'sourceFolder': manifest['sourceFolder'], 'capturedAt': manifest['capturedAt'], 'complete': complete, 'files': sorted(done.values(), key=lambda x: x['path']), 'errors': errors}
        temporary = REPORT.with_name(REPORT.name + '.part')
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        temporary.replace(REPORT)
        if push:
            subprocess.run(['git', 'add', '--all'], cwd=ROOT, check=True)
            changed = subprocess.run(['git', 'diff', '--cached', '--quiet'], cwd=ROOT).returncode
            if changed:
                subprocess.run(['git', '-c', 'user.name=github-actions[bot]', '-c', 'user.email=41898282+github-actions[bot]@users.noreply.github.com', 'commit', '-m', f'Checkpoint Drive import: {len(done)}/{len(manifest["files"])} files'], cwd=ROOT, check=True)
                subprocess.run(['git', 'push', 'origin', 'HEAD:main'], cwd=ROOT, check=True)
    print(f'Import: {len(pending)} remaining files', flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(transfer, item): item for item in pending}
        for processed, future in enumerate(concurrent.futures.as_completed(futures), 1):
            item = futures[future]
            try:
                done[item['id']] = future.result()
                print(f"OK {len(done)}/{len(manifest['files'])}: {item['path']}", flush=True)
            except Exception as exc:
                errors.append({'id': item['id'], 'path': item['path'], 'errorType': type(exc).__name__})
                print('FAILED: ' + item['path'], flush=True)
            if checkpoint_every and processed % checkpoint_every == 0:
                try:
                    save_report(push=True)
                except subprocess.CalledProcessError:
                    print('Checkpoint push failed; verified local files are retained and the final save will retry.', flush=True)
    for folder in manifest.get('directories', []):
        directory = destination({'path': folder, 'mimeType': 'application/vnd.google-apps.folder'})
        directory.mkdir(parents=True, exist_ok=True)
        if not any(directory.iterdir()):
            (directory / '.gitkeep').touch()
    save_report(complete=not errors and len(done) == len(manifest['files']), push=bool(checkpoint_every))
    if errors:
        raise SystemExit(f'{len(errors)} files failed. See import-report.json; completed files are retained.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--checkpoint-every', type=int, default=0, help='Commit and push verified progress to main every N processed files (CI only).')
    args = parser.parse_args()
    if args.checkpoint_every < 0:
        parser.error('--checkpoint-every must not be negative')
    main(args.checkpoint_every)
