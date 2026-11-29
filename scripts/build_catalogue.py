"""Build Pages from files and metadata, without executing repository assets."""
import argparse
import copy
import json
import pathlib
import re
import shutil
from urllib.parse import quote

FAMILIES = {'Animations': 'Animations', 'Characters': 'Personnages', 'Vehicles': 'Transports', 'Environments': 'Environnements', 'Weapons': 'Armes', 'Props': 'Accessoires', 'Packs': 'Packs', 'Inbox': 'À classer'}
MODEL_EXTENSIONS = {'.fbx', '.glb', '.gltf', '.obj', '.blend', '.3ds', '.mb', '.ma', '.c4d', '.usdz', '.zip', '.rar', '.7z'}
IMAGES = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.svg'}


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def file_size(path):
    if path.stat().st_size < 1024:
        match = re.search(rb'\nsize (\d+)\n', path.read_bytes())
        if path.read_bytes().startswith(b'version https://git-lfs.github.com/spec/v1') and match:
            return int(match[1])
    return path.stat().st_size


def safe_file(root, relative):
    path = root / relative
    return path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root.resolve())


def build(source, output, repository, revision, preview):
    source, output = pathlib.Path(source), pathlib.Path(output)
    raw = source / 'catalogue-3d.json'
    if not raw.is_file():
        raise ValueError('Catalogue missing: finish the Drive import first')
    catalog = copy.deepcopy(json.loads(raw.read_text()))
    if not isinstance(catalog.get('assets'), list):
        raise ValueError('Expected catalogue.assets array')
    assets, known = [], set()
    manifest_path = source / '_migration/drive-manifest.json'
    manifest_files = json.loads(manifest_path.read_text())['files'] if manifest_path.exists() else []
    drive_paths = {f['id']: f['path'] for f in manifest_files}
    original_paths = {f['path']: f.get('originalPath', f['path']) for f in manifest_files}
    for asset in catalog['assets']:
        for f in asset['files']:
            if f.get('id') in drive_paths and safe_file(source, drive_paths[f['id']]):
                f['path'] = drive_paths[f['id']]
        thumbnail_id = re.search(r'/d/([^/]+)', asset.get('thumbnailDriveUrl') or '')
        if thumbnail_id and thumbnail_id[1] in drive_paths and safe_file(source, drive_paths[thumbnail_id[1]]):
            asset['thumbnail'] = drive_paths[thumbnail_id[1]]
        asset['files'] = [f for f in asset['files'] if safe_file(source, f['path'])]
        if asset['files']:
            parents = {str(pathlib.PurePosixPath(f['path']).parent) for f in asset['files']}
            if len(parents) == 1:
                asset['folder'] = parents.pop()
            assets.append(asset)
            known.update(f['path'] for f in asset['files'])
    image_map = {p.with_suffix('').as_posix(): p.as_posix() for p in source.rglob('*') if p.is_file() and not p.is_symlink() and p.suffix.lower() in IMAGES and p.relative_to(source).parts[0] in FAMILIES}
    models = sorted(p for p in source.rglob('*') if p.is_file() and not p.is_symlink() and p.relative_to(source).parts[0] in FAMILIES and (p.suffix.lower() in MODEL_EXTENSIONS or p.name.lower().endswith('.gltf.json')))
    groups = {}
    for path in models:
        relative = path.relative_to(source).as_posix()
        if relative in known:
            continue
        original = original_paths.get(relative, relative)
        key = original[:-10] if original.lower().endswith('.gltf.json') else str(pathlib.PurePosixPath(original).with_suffix(''))
        groups.setdefault(key, []).append({'name': path.name, 'path': relative, 'sizeBytes': file_size(path)})
    for key, files in groups.items():
        path = pathlib.PurePosixPath(key)
        parts = path.parts
        absolute_key = (source / key).as_posix()
        thumb = image_map.get(absolute_key)
        thumb = pathlib.Path(thumb).relative_to(source).as_posix() if thumb else None
        assets.append({'id': 'path:' + key, 'name': path.name, 'folder': str(path.parent), 'category': FAMILIES[parts[0]], 'subcategory': parts[1] if len(parts) > 2 else '', 'gender': parts[1] if parts[0] == 'Characters' and len(parts) > 2 and parts[1] in {'Male', 'Female'} else 'Unknown', 'source': 'Non renseignée', 'thumbnail': thumb, 'previewStatus': 'available' if thumb else 'missing', 'files': files})
    missing_images, missing_models = [], []
    for asset in assets:
        thumbnail = asset.get('thumbnail')
        if thumbnail and not safe_file(source, thumbnail):
            missing_images.append(thumbnail)
            asset['thumbnail'] = None
        if not asset.get('thumbnail'):
            missing_models.append(asset['name'])
            asset['previewStatus'] = 'missing'
        for f in asset['files']:
            path = source / f['path']
            f['sizeBytes'] = file_size(path)
            relative = quote(f['path'], safe='/')
            f['githubUrl'] = f'https://github.com/{repository}/blob/{revision}/{relative}'
            # LFS binaries are served from media; ordinary text formats use raw.
            is_lfs = path.stat().st_size < 1024 and path.read_bytes().startswith(b'version https://git-lfs.github.com/spec/v1')
            lfs_extensions = MODEL_EXTENSIONS - {'.gltf'}
            f['downloadUrl'] = (f'https://media.githubusercontent.com/media/{repository}/{revision}/{relative}' if is_lfs or path.suffix.lower() in lfs_extensions else f'https://raw.githubusercontent.com/{repository}/{revision}/{relative}')
    if missing_images:
        raise ValueError('Referenced images absent: ' + ', '.join(missing_images))
    catalog['assets'] = sorted(assets, key=lambda a: (a['category'], a['name'].casefold()))
    catalog['coverage'] = {'complete': not missing_models, 'inventoryComplete': True, 'previewsComplete': not missing_models, 'note': f"{len(models)} fichiers 3D · {len(assets)} entrées · {len(missing_models)} aperçus à compléter. Les modèles sont stockés dans GitHub avec Git LFS. Les aperçus de packs peuvent être représentatifs."}
    catalog['github'] = {'repository': repository, 'revision': revision, 'preview': preview}
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    for path in source.rglob('*'):
        relative = path.relative_to(source)
        if not path.is_file() or path.is_symlink() or relative.parts[0].startswith(('.', '_')) or relative.parts[0] in {'scripts', 'docs'}:
            continue
        if path.name.lower().endswith('.gltf.json'):
            continue
        if path.suffix.lower() in IMAGES | {'.html', '.json'} and path.stat().st_size < 20_000_000:
            target = output / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
    html = (source / 'index.html').read_text()
    # Keep the existing catalogue UI; load images as separate cached files.
    html, images_replaced = re.subn(r'(<script\b[^>]*\bid=[\'\"]images[\'\"][^>]*>).*?(</script>)', r'\g<1>{}\2', html, flags=re.S)
    html, data_replaced = re.subn(r'(<script\b[^>]*\bid=[\'\"]data[\'\"][^>]*>).*?(</script>)', lambda m: m[1] + json.dumps(catalog, ensure_ascii=False).replace('<', '\\u003c') + m[2], html, flags=re.S)
    if images_replaced != 1 or data_replaced != 1:
        raise ValueError('Expected embedded catalogue and image JSON blocks')
    html = html.replace('Asset library / 15 novembre 2026', 'Asset library / GitHub')
    html = html.replace('href="README.md"', f'href="https://github.com/{repository}#readme" target="_blank" rel="noopener"')
    marker = "const link=el('a','Ouvrir dans Drive');"
    replacement = "const gh=el('a','Télécharger depuis GitHub');if(f.downloadUrl){gh.href=f.downloadUrl;gh.target='_blank';gh.rel='noopener';li.append(gh,el('br'))}const link=el('a','Source Drive');"
    if marker in html:
        html = html.replace(marker, replacement)
    elif replacement not in html:
        raise ValueError('Unable to add GitHub download links to the catalogue')
    if preview:
        html = html.replace('<header>', '<header><p class="notice">PRÉVISUALISATION — cette version n’est pas encore dans main.</p>', 1)
    (output / 'index.html').write_text(html)
    (output / 'catalogue-3d.html').write_text(html)
    detailed = output / 'Characters/index.html'
    if detailed.exists():
        detailed.write_text(detailed.read_text().replace('href="catalogue-3d.html"', 'href="../catalogue-3d.html"'))
    dump(output / 'catalogue-3d.json', catalog)
    audit = {'entries': len(assets), 'modelFiles': len(models), 'newEntries': len(groups), 'missingPreviews': missing_models, 'siteBytes': sum(x.stat().st_size for x in output.rglob('*') if x.is_file())}
    dump(output / 'catalogue-audit.json', audit)
    (output / '.nojekyll').touch()
    if audit['siteBytes'] > 900_000_000:
        raise ValueError('Pages artifact approaches the 1 GB limit')
    print(json.dumps(audit, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', default='.')
    parser.add_argument('--output', default='_site')
    parser.add_argument('--repository', default='adrien426/3D')
    parser.add_argument('--revision', required=True)
    parser.add_argument('--preview', action='store_true')
    args = parser.parse_args()
    build(args.source, args.output, args.repository, args.revision, args.preview)
