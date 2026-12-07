"""Create an independent local-image vault and restore the original remote-image vault."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import zipfile

PROJECT = Path(__file__).resolve().parent.parent
SOURCE = PROJECT / 'content'
WORK = PROJECT / 'verification' / 'image-localization'
DESTINATION = PROJECT.parent / 'quartz-local-webp'
ARCHIVE = PROJECT.parent / 'quartz-local-webp.zip'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    manifest = json.loads((WORK / 'manifest.json').read_text(encoding='utf-8'))
    assert not manifest['failures']
    assert not DESTINATION.exists(), 'Destination already exists; leave it intact.'
    assert not ARCHIVE.exists(), 'Archive already exists; leave it intact.'
    for document in manifest['documents']:
        current = SOURCE / document['file']
        original = WORK / 'backup' / document['file']
        assert sha(current.read_bytes()) == document['localSha256'], str(current)
        assert sha(original.read_bytes()) == document['originalSha256'], str(original)

    shutil.copytree(SOURCE, DESTINATION, ignore=shutil.ignore_patterns('.obsidian', '.obsidian.vimrc'))

    local_references = 0
    for document in manifest['documents']:
        relative = document['file']
        original_bytes = (WORK / 'backup' / relative).read_bytes()
        expected = original_bytes.decode('utf-8')
        prefix = 'Private/_local-images' if relative.startswith('Private/') else '_local-images'
        for image in sorted(manifest['images'], key=lambda item: len(item['url']), reverse=True):
            url = image['url']
            if url not in expected:
                continue
            target = DESTINATION / prefix / Path(image['optimized']).name
            assert target.is_file(), str(target)
            assert sha(target.read_bytes()) == image['localSha256'], str(target)
            reference = os.path.relpath(target, (DESTINATION / relative).parent).replace('\\', '/')
            if not reference.startswith('.'):
                reference = './' + reference
            local_references += expected.count(url)
            expected = expected.replace(url, reference)
        assert (DESTINATION / relative).read_bytes() == expected.encode('utf-8'), relative

    # Restore only the exact documents changed by this migration, byte for byte.
    for document in manifest['documents']:
        relative = document['file']
        original = (WORK / 'backup' / relative).read_bytes()
        (SOURCE / relative).write_bytes(original)
        assert (SOURCE / relative).read_bytes() == original

    # Remove only recorded generated images after checking their absolute paths and hashes.
    generated_directories = set()
    for image in manifest['images']:
        for relative in image['targets']:
            target = (SOURCE / relative).resolve()
            assert target.is_relative_to(SOURCE.resolve())
            assert target.parent in {(SOURCE / '_local-images').resolve(), (SOURCE / 'Private/_local-images').resolve()}
            assert sha(target.read_bytes()) == image['localSha256']
            target.unlink()
            generated_directories.add(target.parent)
    for directory in generated_directories:
        if not any(directory.iterdir()):
            directory.rmdir()

    # Verify all non-generated source files are still represented in the independent copy.
    migrated = {item['file'] for item in manifest['documents']}
    source_files = 0
    for file in SOURCE.rglob('*'):
        if not file.is_file() or '.obsidian' in file.parts or file.name == '.obsidian.vimrc':
            continue
        relative = file.relative_to(SOURCE).as_posix()
        source_files += 1
        if relative not in migrated:
            assert (DESTINATION / relative).read_bytes() == file.read_bytes(), relative

    summary = manifest['summary']
    reduction = round((1 - summary['localBytes'] / summary['originalBytes']) * 100, 2)
    readme = (
        '博客本地图片版本\n\n'
        f'原博客目录：{SOURCE}\n'
        '原博客图床链接和文件内容已保留，本目录是独立副本。\n'
        '此目录包含 Markdown 笔记和 WebP 图片，不含构建后的静态站点。\n'
        '公开图片位于 _local-images，Private 笔记的图片位于 Private/_local-images。\n'
        '本地引用使用相对路径，请保持目录结构。此副本含 Private 笔记。\n'
        f'图片：{summary["images"]} 张；引用：{local_references} 处。\n'
        f'原图总大小：{summary["originalBytes"]} 字节；WebP：{summary["localBytes"]} 字节；减少 {reduction}%。\n'
        'PNG 截图采用无损 WebP；JPEG 采用质量 88；不缩小分辨率。\n'
    )
    (DESTINATION / '本地图片版本说明.txt').write_text(readme, encoding='utf-8')
    assert (DESTINATION / '本地图片版本说明.txt').read_text(encoding='utf-8') == readme

    with zipfile.ZipFile(ARCHIVE, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as bundle:
        for file in DESTINATION.rglob('*'):
            if file.is_file():
                bundle.write(file, file.relative_to(DESTINATION.parent).as_posix())
    with zipfile.ZipFile(ARCHIVE) as bundle:
        assert bundle.testzip() is None
        for document in manifest['documents']:
            relative = document['file']
            assert bundle.read(f'{DESTINATION.name}/{relative}') == (DESTINATION / relative).read_bytes()
        archive_files = len(bundle.namelist())

    report = {
        'images': summary['images'], 'migratedDocuments': len(manifest['documents']),
        'localReferences': local_references, 'sourceFiles': source_files,
        'originalBytes': summary['originalBytes'], 'webpBytes': summary['localBytes'],
        'reductionPercent': reduction, 'originalDocumentsRestored': True,
        'imagePathsAndHashesVerified': True, 'archiveCrcVerified': True,
        'archiveFiles': archive_files, 'archiveBytes': ARCHIVE.stat().st_size,
        'archiveSha256': sha(ARCHIVE.read_bytes()),
        'destination': str(DESTINATION), 'archive': str(ARCHIVE),
    }
    report_path = WORK / 'validation.json'
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    assert json.loads(report_path.read_text(encoding='utf-8')) == report
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
