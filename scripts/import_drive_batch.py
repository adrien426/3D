"""Import a verified batch into an import branch, never into main."""
import argparse
import concurrent.futures
import hashlib
import json
import os
import pathlib
import subprocess
import time


def checksum(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def matches(path, item):
    if not path.is_file():
        return False
    if path.stat().st_size < 1024:
        text = path.read_text(errors='replace')
        if text.startswith('version https://git-lfs.github.com/spec/v1'):
            return ('oid sha256:' + item['sha256']) in text and ('size ' + str(item['sizeBytes'])) in text
    return path.stat().st_size == item['sizeBytes'] and checksum(path) == item['sha256']


def main(manifest_path, branch):
    if not branch.startswith('imports/') or branch in {'main', 'gh-pages'}:
        raise ValueError('Batch imports must target an imports/ branch')
    if os.environ.get('GITHUB_REF_NAME', branch) != branch:
        raise ValueError('Checkout branch differs from the requested import branch')
    root = pathlib.Path.cwd().resolve()
    manifest_path = pathlib.Path(manifest_path)
    manifest = json.loads(manifest_path.read_text())
    import gdown
    import requests
    original_request = requests.sessions.Session.request
    def bounded(session, method, url, **kwargs):
        if kwargs.get('timeout') is None:
            kwargs['timeout'] = (30, 120)
        return original_request(session, method, url, **kwargs)
    requests.sessions.Session.request = bounded

    def download(item):
        relative = pathlib.PurePosixPath(item['path'])
        if relative.is_absolute() or '..' in relative.parts or relative.parts[0] not in {'Animations', 'Weapons', 'Characters', 'Vehicles', 'Props', 'Environments', 'Packs'}:
            raise ValueError('Unsafe destination')
        path = root.joinpath(*relative.parts)
        if path.is_symlink():
            raise ValueError('Symlink destination')
        if matches(path, item):
            return {**item, 'status': 'already-imported'}
        if path.exists():
            raise ValueError('Existing destination has different content')
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + '.part')
        for attempt in range(4):
            try:
                result = gdown.download(id=item['id'], output=str(part), quiet=True, use_cookies=False)
                if not result or part.stat().st_size != item['sizeBytes'] or checksum(part) != item['sha256']:
                    raise ValueError('Source size or SHA-256 differs from verified Drive input')
                part.replace(path)
                return {**item, 'status': 'imported'}
            except Exception:
                part.unlink(missing_ok=True)
                if attempt == 3:
                    raise
                time.sleep(2 ** attempt)

    completed, errors = [], []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(download, item): item for item in manifest['files']}
        for future in concurrent.futures.as_completed(futures):
            item = futures[future]
            try:
                completed.append(future.result())
                print('VERIFIED ' + item['path'], flush=True)
            except Exception as error:
                errors.append({'id': item['id'], 'path': item['path'], 'errorType': type(error).__name__})
                print('FAILED ' + item['path'], flush=True)
    report = {'sourceFolder': manifest['sourceFolder'], 'branch': branch, 'complete': not errors, 'files': sorted(completed, key=lambda x: x['path']), 'reused': manifest.get('reused', []), 'errors': errors}
    report_path = manifest_path.with_name('import-report.json')
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    subprocess.run(['git', 'add', '--all'], check=True)
    if subprocess.run(['git', 'diff', '--cached', '--quiet']).returncode:
        subprocess.run(['git', '-c', 'user.name=github-actions[bot]', '-c', 'user.email=41898282+github-actions[bot]@users.noreply.github.com', 'commit', '-m', 'Import verified Drive models into the review branch'], check=True)
        subprocess.run(['git', 'push', 'origin', 'HEAD:refs/heads/' + branch], check=True)
    if errors:
        raise SystemExit(f'{len(errors)} batch files could not be copied; see import-report.json')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest', required=True)
    parser.add_argument('--branch', required=True)
    args = parser.parse_args()
    main(args.manifest, args.branch)
