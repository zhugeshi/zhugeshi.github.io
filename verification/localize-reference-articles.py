"""Archive only directly cited articles; keep the original blog untouched."""
from pathlib import Path
import concurrent.futures
import hashlib
import html
import io
import ipaddress
import json
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT / 'verification/article-localization-deps'))
from bs4 import BeautifulSoup
from markdownify import markdownify
from PIL import Image, ImageOps

ROOT = PROJECT.parent / 'quartz-local-webp'
WORK = PROJECT / 'verification/article-localization'
ARTICLES = ROOT / '_reference-articles'
ASSETS = ARTICLES / 'assets'
HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36'}
CSS = 'body{max-width:960px;margin:40px auto;padding:0 24px;font:17px/1.8 system-ui,sans-serif;color:#222}img{max-width:100%;height:auto}pre{overflow:auto;background:#f3f4f6;padding:16px}table{display:block;overflow:auto;border-collapse:collapse}td,th{border:1px solid #ddd;padding:6px}a{color:#1769aa}.origin{font-size:14px;color:#666}blockquote{border-left:3px solid #ddd;margin-left:0;padding-left:16px}'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def key(url):
    return digest(url.encode())[:20]


def normalized(url):
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, ''))


def public_url(url):
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or '').lower()
    if parts.scheme not in ('http', 'https') or not host or host == 'localhost' or host.endswith(('.localhost', '.local')):
        return False
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        return True


def request(url, referer=None):
    if not public_url(url):
        raise ValueError('Not a public HTTP URL')
    parts = urllib.parse.urlsplit(url)
    encoded = urllib.parse.urlunsplit((parts.scheme, parts.netloc,
        urllib.parse.quote(parts.path, safe='/%:@!$&\'()*+,;=-._~'),
        urllib.parse.quote(parts.query, safe='%=&+/:?@!$\'()*;,~-._'), ''))
    headers = dict(HEADERS)
    if referer:
        headers['Referer'] = referer
    failure = None
    for attempt in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(encoded, headers=headers), timeout=25) as response:
                if not public_url(response.url):
                    raise ValueError('Redirected to a non-public URL')
                return response.read(), response.headers.get_content_charset() or 'utf-8', response.url
        except Exception as error:
            failure = error
            if isinstance(error, urllib.error.HTTPError) and error.code in (403, 404, 410, 521):
                break
            time.sleep(0.4)
    raise failure


def extract_article(markup, url):
    soup = BeautifulSoup(markup, 'html.parser')
    for node in soup.select('script, style, noscript, iframe, form, nav, button, .mw-editsection, .navbox, .printfooter'):
        node.decompose()
    selectors = ['#cnblogs_post_body', '#content_views', '#js_content', '.mw-parser-output',
        '#article-container', '.post-content', '.post-body', '.entry-content', '.markdown-body',
        '.theme-doc-markdown', '.md-content__inner', '[itemprop="articleBody"]', 'article', 'main']
    article = None
    for selector in selectors:
        matches = soup.select(selector)
        if matches:
            candidate = max(matches, key=lambda node: len(node.get_text(' ', strip=True)))
            if len(candidate.get_text(' ', strip=True)) >= 180:
                article = candidate
                break
    title_node = soup.select_one('#activity-name') or soup.select_one('#cb_post_title_url') or soup.select_one('h1') or soup.title
    title = title_node.get_text(' ', strip=True) if title_node else url
    if article is None:
        raise ValueError(f'No article body found: {title[:100]}')
    text = article.get_text(' ', strip=True)
    if len(text) < 180 or ('环境异常' in title and len(text) < 1500):
        raise ValueError(f'Challenge or empty article: {title[:100]}')
    for node in article.find_all(True):
        for attr in list(node.attrs):
            if attr.startswith('on') or attr in ('style', 'srcset', 'sizes'):
                del node[attr]
    return title, article


def fetch_article(url):
    cache = WORK / 'raw' / f'{key(url)}.html'
    try:
        if cache.exists():
            markup = cache.read_text(encoding='utf-8')
            final_url = normalized(url)
        else:
            data, encoding, final_url = request(url)
            markup = data.decode(encoding, errors='replace')
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(markup, encoding='utf-8')
        title, body = extract_article(markup, url)
        return {'url': url, 'finalUrl': final_url, 'title': title, 'body': str(body), 'key': key(url)}
    except Exception as error:
        return {'url': url, 'error': str(error)}


def convert_image(data):
    if re.search(br'<svg[\s>]', data[:2000], re.I):
        return data, '.svg'
    image = Image.open(io.BytesIO(data))
    original_format = image.format
    output = io.BytesIO()
    if getattr(image, 'is_animated', False):
        frames, durations = [], []
        for index in range(image.n_frames):
            image.seek(index)
            frames.append(image.convert('RGBA'))
            durations.append(image.info.get('duration', 100))
        frames[0].save(output, format='WEBP', lossless=True, save_all=True,
            append_images=frames[1:], duration=durations, loop=image.info.get('loop', 0))
    else:
        image = ImageOps.exif_transpose(image)
        image.save(output, format='WEBP', lossless=original_format in ('PNG', 'GIF'), quality=88, method=5)
    result = output.getvalue()
    with Image.open(io.BytesIO(result)) as check:
        check.verify()
    return result, '.webp'


def fetch_image(job):
    url, referer = job
    cached = WORK / 'images' / key(url)
    try:
        if cached.exists():
            data = cached.read_bytes()
        else:
            data, _, _ = request(url, referer)
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_bytes(data)
        converted, extension = convert_image(data)
        name = f'{key(url)}{extension}'
        (ASSETS / name).write_bytes(converted)
        return {'url': url, 'file': f'assets/{name}', 'bytes': len(converted), 'sha256': digest(converted)}
    except Exception as error:
        return {'url': url, 'error': str(error)}


def image_source(node):
    return node.get('data-src') or node.get('data-original') or node.get('data-lazy-src') or node.get('src')


def archive():
    archive_path = ROOT.with_suffix('.zip')
    temporary = archive_path.with_suffix('.zip.tmp')
    with zipfile.ZipFile(temporary, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as bundle:
        for file in ROOT.rglob('*'):
            if file.is_file():
                bundle.write(file, file.relative_to(ROOT.parent).as_posix())
    with zipfile.ZipFile(temporary) as bundle:
        assert bundle.testzip() is None
        entries = len(bundle.namelist())
    temporary.replace(archive_path)
    return archive_path, entries


def replace_citation(text, url, relative, title):
    def replacement(match):
        before = text[:match.start()]
        after = text[match.end():]
        if before.endswith('](') or re.search(r'(?:href|src)=["\']$', before):
            return relative
        if before.endswith('[') and after.startswith(']('):
            return title
        return f'[{title}]({relative})'
    # Turn explicit autolinks into regular Markdown links first.
    text = text.replace(f'<{url}>', f'[{title}]({relative})')
    return re.subn(re.escape(url), replacement, text)


def main():
    inventory = json.loads((WORK / 'inventory.json').read_text(encoding='utf-8'))
    sources = {file for files in inventory.values() for file in files}
    original_blog_hashes = {str(file): digest(file.read_bytes()) for file in (PROJECT / 'content').rglob('*') if file.is_file()}
    for source in sources:
        backup = WORK / 'backup' / source
        backup.parent.mkdir(parents=True, exist_ok=True)
        if not backup.exists():
            shutil.copyfile(ROOT / source, backup)
    ASSETS.mkdir(parents=True, exist_ok=True)
    (ARTICLES / 'html').mkdir(exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(fetch_article, inventory))
    successes = [item for item in results if 'error' not in item]
    failures = [item for item in results if 'error' in item]
    print(f'Article downloads: {len(successes)}/{len(results)}', flush=True)
    for item in failures:
        print(f'ARTICLE FAILED {item["url"]}: {item["error"]}', flush=True)
    image_jobs = {}
    for item in successes:
        soup = BeautifulSoup(item['body'], 'html.parser')
        for image in soup.select('img'):
            source = image_source(image)
            if source and not source.startswith('data:'):
                url = urllib.parse.urljoin(item['finalUrl'], source)
                if public_url(url):
                    image_jobs.setdefault(url, item['finalUrl'])
    print(f'Downloading {len(image_jobs)} article images', flush=True)
    image_results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for result in pool.map(fetch_image, image_jobs.items()):
            image_results.append(result)
            if len(image_results) % 30 == 0:
                print(f'Images {len(image_results)}/{len(image_jobs)}', flush=True)
    image_map = {item['url']: item for item in image_results if 'error' not in item}
    article_map = {normalized(item['url']): item for item in successes}
    for item in successes:
        soup = BeautifulSoup(item['body'], 'html.parser')
        for image in soup.select('img'):
            source = image_source(image)
            if source and not source.startswith('data:'):
                url = urllib.parse.urljoin(item['finalUrl'], source)
                image['src'] = image_map[url]['file'] if url in image_map else url
            for attr in ('data-src', 'data-original', 'data-lazy-src'):
                image.attrs.pop(attr, None)
        for link in soup.select('a[href]'):
            href = link['href']
            if href.startswith('#'):
                continue
            absolute = urllib.parse.urljoin(item['finalUrl'], href)
            other = article_map.get(normalized(absolute))
            link['href'] = f'{other["key"]}.md' if other else absolute
        title = item['title']
        markdown = f'# {title}\n\n原文：<{item["url"]}>\n\n---\n\n' + markdownify(str(soup), heading_style='ATX')
        md_path = ARTICLES / f'{item["key"]}.md'
        md_path.write_text(markdown, encoding='utf-8')
        item['file'] = md_path.relative_to(ROOT).as_posix()
        item['sha256'] = digest(md_path.read_bytes())
        html_soup = BeautifulSoup(str(soup), 'html.parser')
        for image in html_soup.select('img[src]'):
            if image['src'].startswith('assets/'):
                image['src'] = '../' + image['src']
        for link in html_soup.select('a[href]'):
            if re.fullmatch(r'[a-f0-9]{20}\.md', link['href']):
                link['href'] = link['href'][:-3] + '.html'
        page = '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        page += f'<title>{html.escape(title)}</title><style>{CSS}</style><body><h1>{html.escape(title)}</h1>'
        page += f'<p class="origin">原文：<a href="{html.escape(item["url"], quote=True)}">{html.escape(item["url"])}</a></p><hr>{html_soup}</body></html>'
        (ARTICLES / 'html' / f'{item["key"]}.html').write_text(page, encoding='utf-8')
        del item['body']

    replaced = 0
    for source in sources:
        source_path = ROOT / source
        original = (WORK / 'backup' / source).read_text(encoding='utf-8')
        updated = original
        for item in sorted(successes, key=lambda item: len(item['url']), reverse=True):
            url = item['url']
            if url not in updated:
                continue
            target = ROOT / item['file']
            relative = os_relative(target, source_path.parent)
            # Existing Markdown/HTML links need a bare URL; naked citations need an explicit Markdown link.
            updated, count = replace_citation(updated, url, relative, item['title'])
            replaced += count
        source_path.write_text(updated, encoding='utf-8', newline='')

    index_lines = ['# 本地参考文章', '', '仅归档原笔记直接引用的文章；不递归抓取文章中的外链。', '']
    for item in successes:
        index_lines.append(f'- [{item["title"]}]({item["key"]}.md) · [原文](<{item["url"]}>)')
    index_lines.extend(['', '## 尚未下载的文章', ''])
    for item in failures:
        index_lines.append(f'- <{item["url"]}>：{item["error"]}')
    (ARTICLES / 'index.md').write_text('\n'.join(index_lines) + '\n', encoding='utf-8')
    index_html = '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>本地参考文章</title>'
    index_html += f'<style>{CSS}</style><body><h1>本地参考文章</h1><ul>'
    index_html += ''.join(f'<li><a href="html/{item["key"]}.html">{html.escape(item["title"])}</a></li>' for item in successes)
    index_html += '</ul></body></html>'
    (ARTICLES / 'index.html').write_text(index_html, encoding='utf-8')
    image_failures = [item for item in image_results if 'error' in item]
    report = {'requestedArticles': len(inventory), 'downloadedArticles': len(successes),
        'failedArticles': failures, 'downloadedImages': len(image_map), 'failedImages': image_failures,
        'replacedReferences': replaced, 'articles': successes, 'images': list(image_map.values())}
    (WORK / 'manifest.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    for filename, expected in original_blog_hashes.items():
        assert digest(Path(filename).read_bytes()) == expected, filename
    report['originalBlogUnchanged'] = True
    for item in successes:
        assert digest((ROOT / item['file']).read_bytes()) == item['sha256']
    for item in image_map.values():
        assert digest((ARTICLES / item['file']).read_bytes()) == item['sha256']
    for item in successes:
        assert item['title'].strip(), item['url']
        page = BeautifulSoup((ARTICLES / 'html' / f'{item["key"]}.html').read_text(encoding='utf-8'), 'html.parser')
        for image in page.select('img[src]'):
            if image['src'].startswith('../assets/'):
                assert (ARTICLES / 'html' / image['src']).is_file(), image['src']
        for link in page.select('a[href]'):
            if re.fullmatch(r'[a-f0-9]{20}\.html', link['href']):
                assert (ARTICLES / 'html' / link['href']).is_file(), link['href']
    (ROOT / '参考文章下载结果.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    info = ROOT / '本地图片版本说明.txt'
    original_info = info.read_text(encoding='utf-8').split('\n参考文章归档：')[0]
    info.write_text(original_info + f'\n参考文章归档：成功 {len(successes)}/{len(inventory)} 篇，配图 {len(image_map)} 张。\n'
        + '入口：_reference-articles/index.md 或 _reference-articles/index.html。\n'
        + '失败项目保留原外链，明细见参考文章下载结果.json。\n', encoding='utf-8')
    archive_path, entries = archive()
    validation = {'downloadedArticles': len(successes), 'requestedArticles': len(inventory),
        'downloadedImages': len(image_map), 'failedImages': len(image_failures),
        'failedArticles': len(failures), 'replacedReferences': replaced, 'originalBlogUnchanged': True,
        'archive': str(archive_path), 'archiveFiles': entries, 'archiveBytes': archive_path.stat().st_size,
        'archiveSha256': digest(archive_path.read_bytes()), 'entry': str(ARTICLES / 'index.html')}
    (WORK / 'validation.json').write_text(json.dumps(validation, ensure_ascii=False, indent=2), encoding='utf-8')
    with zipfile.ZipFile(archive_path) as bundle:
        assert bundle.testzip() is None
        assert bundle.read(f'{ROOT.name}/_reference-articles/index.html') == (ARTICLES / 'index.html').read_bytes()
    assert json.loads((WORK / 'validation.json').read_text(encoding='utf-8')) == validation
    print(json.dumps(validation, ensure_ascii=False, indent=2), flush=True)


def os_relative(target, parent):
    import os
    relative = os.path.relpath(target, parent).replace('\\', '/')
    return relative if relative.startswith('.') else './' + relative


if __name__ == '__main__':
    main()
