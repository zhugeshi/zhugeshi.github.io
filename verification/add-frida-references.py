"""Add six verified official references to the named Frida note and its local copy."""
from pathlib import Path
import concurrent.futures
import html
import importlib.util
import json
import re
import shutil

PROJECT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('archiver', Path(__file__).with_name('localize-reference-articles.py'))
archiver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(archiver)

NOTE = Path('Private/安卓逆向/frida 使用方法.md')
ITEMS = [
    ('安装指南', 'installation', '了解 Frida 与 frida-tools 的安装方式，作为环境配置的入口。'),
    ('快速入门', 'quickstart', '通过官方示例理解 Frida 的基本工作方式和函数跟踪流程。'),
    ('Android 使用教程', 'android', '整理 Android 设备连接、运行环境和基础函数跟踪的使用方法。'),
    ('Functions：函数操作入门', 'functions', '学习观察函数调用、参数和返回结果，以及 Native 层函数交互的基本概念。'),
    ('Messages：脚本消息通信', 'messages', '理解注入脚本与 Python 宿主之间如何发送、接收消息及处理脚本错误。'),
    ('JavaScript API 参考', 'javascript-api', '按需查询 Java、Process、Module、Interceptor 等接口的参数和行为。'),
]


def main():
    backup = archiver.WORK / 'frida-additions'
    backup.mkdir(exist_ok=True)
    original = PROJECT / 'content' / NOTE
    local = archiver.ROOT / NOTE
    original_bytes, local_bytes = original.read_bytes(), local.read_bytes()
    assert b'## \xe5\x8f\x82\xe8\x80\x83\xe6\x96\x87\xe7\xab\xa0' not in original_bytes, 'Reference section already exists'
    shutil.copyfile(original, backup / 'original-note.md')
    shutil.copyfile(local, backup / 'local-note.md')
    urls = [f'https://frida.re/docs/{slug}/' for _, slug, _ in ITEMS]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        articles = list(pool.map(archiver.fetch_article, urls))
    assert all('error' not in article for article in articles), articles
    new_images = []
    for article in articles:
        soup = archiver.BeautifulSoup(article['body'], 'html.parser')
        for image in soup.select('img'):
            src = archiver.image_source(image)
            if not src or src.startswith('data:'):
                continue
            url = archiver.urllib.parse.urljoin(article['finalUrl'], src)
            result = archiver.fetch_image((url, article['finalUrl']))
            assert 'error' not in result, result
            image['src'] = result['file']
            new_images.append(result)
        for link in soup.select('a[href]'):
            if not link['href'].startswith('#'):
                link['href'] = archiver.urllib.parse.urljoin(article['finalUrl'], link['href'])
        text = f'# {article["title"]}\n\n原文：<{article["url"]}>\n\n---\n\n'
        text += archiver.markdownify(str(soup), heading_style='ATX')
        filename = archiver.ARTICLES / f'{article["key"]}.md'
        filename.write_text(text, encoding='utf-8')
        article['file'] = filename.relative_to(archiver.ROOT).as_posix()
        article['sha256'] = archiver.digest(filename.read_bytes())
        for image in soup.select('img[src]'):
            if image['src'].startswith('assets/'):
                image['src'] = '../' + image['src']
        page = '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        page += f'<title>{html.escape(article["title"])}</title><style>{archiver.CSS}</style><body>'
        page += f'<h1>{html.escape(article["title"])}</h1><p>原文：<a href="{article["url"]}">{article["url"]}</a></p><hr>{soup}</body></html>'
        (archiver.ARTICLES / 'html' / f'{article["key"]}.html').write_text(page, encoding='utf-8')
        del article['body']

    intro = '\n\n## 参考文章\n\n以下均为 Frida 官方文档，建议按“安装 → 快速入门 → Android → Functions → Messages”的顺序阅读，API 文档用于随时查阅。\n\n'
    online, offline = intro, intro
    for (title, _, description), article in zip(ITEMS, articles):
        online += f'- [{title}]({article["url"]})：{description}\n'
        relative = archiver.os_relative(archiver.ROOT / article['file'], local.parent)
        offline += f'- [{title}]({relative})：{description} [原文]({article["url"]})\n'
    original.write_bytes(original_bytes.rstrip() + online.encode('utf-8'))
    local.write_bytes(local_bytes.rstrip() + offline.encode('utf-8'))
    assert original.read_bytes().startswith(original_bytes.rstrip())
    assert local.read_bytes().startswith(local_bytes.rstrip())
    assert all(article['url'] in original.read_text(encoding='utf-8') for article in articles)
    for article in articles:
        assert archiver.digest((archiver.ROOT / article['file']).read_bytes()) == article['sha256']
        assert (archiver.ARTICLES / 'html' / f'{article["key"]}.html').is_file()

    index = archiver.ARTICLES / 'index.md'
    index.write_text(index.read_text(encoding='utf-8') + '\n## Frida 官方教程\n\n' + '\n'.join(
        f'- [{title}]({article["key"]}.md)' for (title, _, _), article in zip(ITEMS, articles)) + '\n', encoding='utf-8')
    index_html = archiver.ARTICLES / 'index.html'
    html_links = ''.join(f'<li><a href="html/{article["key"]}.html">Frida：{html.escape(title)}</a></li>'
        for (title, _, _), article in zip(ITEMS, articles))
    index_html.write_text(index_html.read_text(encoding='utf-8').replace('</ul>', html_links + '</ul>'), encoding='utf-8')
    report_path = archiver.ROOT / '参考文章下载结果.json'
    report = json.loads(report_path.read_text(encoding='utf-8'))
    report['requestedArticles'] += len(articles)
    report['downloadedArticles'] += len(articles)
    report['articles'].extend(articles)
    report['images'].extend(new_images)
    report['downloadedImages'] += len(new_images)
    report.pop('originalBlogUnchanged', None)
    report['requestedOriginalNoteUpdates'] = [NOTE.as_posix()]
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    (archiver.WORK / 'manifest.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    info = archiver.ROOT / '本地图片版本说明.txt'
    contents = re.sub(r'成功 \d+/\d+ 篇，配图 \d+ 张',
        f'成功 {report["downloadedArticles"]}/{report["requestedArticles"]} 篇，配图 {report["downloadedImages"]} 张', info.read_text(encoding='utf-8'))
    info.write_text(contents, encoding='utf-8')
    archive, entries = archiver.archive()
    with archiver.zipfile.ZipFile(archive) as bundle:
        assert bundle.testzip() is None
        assert bundle.read(f'{archiver.ROOT.name}/{NOTE.as_posix()}') == local.read_bytes()
        for article in articles:
            assert bundle.read(f'{archiver.ROOT.name}/{article["file"]}') == (archiver.ROOT / article['file']).read_bytes()
    result = {'addedArticles': len(articles), 'originalNote': str(original), 'localNote': str(local),
        'archive': str(archive), 'archiveFiles': entries, 'archiveSha256': archiver.digest(archive.read_bytes()),
        'originalContentPreserved': True, 'localLinksVerified': True, 'archiveCrcVerified': True}
    (backup / 'validation.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    assert json.loads((backup / 'validation.json').read_text(encoding='utf-8')) == result
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
