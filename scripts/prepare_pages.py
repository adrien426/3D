"""Keep production and PR previews together in the Pages publishing branch."""
import argparse
import base64
import os
import pathlib
import shutil
import subprocess


def git(*args, cwd=None, check=True):
    env = os.environ.copy()
    env.setdefault('GIT_LFS_SKIP_SMUDGE', '1')
    # A worktree may not match checkout's credential includeIf configuration.
    # Supply the existing job token only in the child process environment.
    if env.get('GH_TOKEN'):
        start = int(env.get('GIT_CONFIG_COUNT', '0'))
        header = 'AUTHORIZATION: basic ' + base64.b64encode(('x-access-token:' + env['GH_TOKEN']).encode()).decode()
        for i, value in enumerate(('', header), start):
            env[f'GIT_CONFIG_KEY_{i}'] = 'http.https://github.com/.extraheader'
            env[f'GIT_CONFIG_VALUE_{i}'] = value
        env['GIT_CONFIG_COUNT'] = str(start + 2)
    return subprocess.run(['git', *args], cwd=cwd, check=check, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)


def clean_closed_previews(output):
    """Production replaces the merged-close job, and cleans its old previews."""
    previews = output / 'pr-preview'
    repository = os.environ.get('GITHUB_REPOSITORY')
    if not previews.is_dir() or not repository or not os.environ.get('GH_TOKEN'):
        return
    for path in previews.iterdir():
        if not path.is_dir() or path.is_symlink() or not path.name.startswith('pr-'):
            continue
        number = path.name[3:]
        if not number.isdigit():
            continue
        state = subprocess.run(['gh', 'api', f'repos/{repository}/pulls/{number}', '--jq', '.state'], check=True, text=True, stdout=subprocess.PIPE).stdout.strip()
        if state == 'closed':
            shutil.rmtree(path)


def prepare(site, output, preview, remove):
    output = pathlib.Path(output).resolve()
    if output.exists():
        raise ValueError('Pages worktree must be a new directory')
    existing = git('ls-remote', '--heads', 'origin', 'gh-pages').stdout.strip()
    if existing:
        git('fetch', '--depth=1', 'origin', 'gh-pages')
        git('worktree', 'add', '--detach', str(output), 'FETCH_HEAD')
    else:
        git('worktree', 'add', '--detach', str(output), 'HEAD')
        git('switch', '--orphan', 'pages-work', cwd=output)
        # Ignored files are not part of the new publishing branch.
        for path in output.iterdir():
            if path.name != '.git':
                shutil.rmtree(path) if path.is_dir() else path.unlink()
    if preview:
        if not preview.isdigit():
            raise ValueError('PR number must be numeric')
        target = output / 'pr-preview' / ('pr-' + preview)
        if target.exists():
            shutil.rmtree(target)
    else:
        target = output
        clean_closed_previews(output)
        for path in output.iterdir():
            if path.name not in {'.git', 'pr-preview'}:
                shutil.rmtree(path) if path.is_dir() else path.unlink()
    if not remove:
        shutil.copytree(site, target, dirs_exist_ok=True)
    if not (output / 'index.html').is_file():
        raise ValueError('Publish production once before creating previews')
    (output / '.nojekyll').touch()
    total = sum(p.stat().st_size for p in output.rglob('*') if p.is_file() and p.name != '.git')
    if total > 900_000_000:
        raise ValueError('Production and previews together exceed the 900 MB safety limit; close old PRs')
    git('add', '--all', cwd=output)
    if git('diff', '--cached', '--quiet', cwd=output, check=False).returncode:
        git('-c', 'user.name=github-actions[bot]', '-c', 'user.email=41898282+github-actions[bot]@users.noreply.github.com', 'commit', '-m', 'Publish catalogue' + (f' preview #{preview}' if preview else ''), cwd=output)
        git('push', 'origin', 'HEAD:refs/heads/gh-pages', cwd=output)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--site', default='_site')
    p.add_argument('--output', required=True)
    p.add_argument('--preview', default='')
    p.add_argument('--remove', action='store_true')
    a = p.parse_args()
    prepare(a.site, a.output, a.preview, a.remove)
