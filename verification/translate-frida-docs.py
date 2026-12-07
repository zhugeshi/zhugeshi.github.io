"""Create Chinese reference translations while preserving every code block and URL."""
from pathlib import Path
import collections
import concurrent.futures
import html
import importlib.util
import json
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request

PROJECT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('archiver', Path(__file__).with_name('localize-reference-articles.py'))
archiver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(archiver)
import markdown

WORK = archiver.WORK / 'frida-chinese'
FENCE = re.compile(r'^```[^\n]*\n.*?^```[^\S\n]*(?:\n|$)', re.M | re.S)
INLINE = re.compile(r'(`+)(.*?)\1', re.S)
TOKEN = re.compile(r'__FRIDA_\d{6}__')
DESTINATIONS = re.compile(r'(?<=\]\()[^\n]*?(?=\))|<https?://[^>]+>|https?://[^\s<>)]+')
NAMES = re.compile(r'\b(?:Frida|JavaScript|TypeScript|Python|Java|Android|ObjC|GumJS|REPL|CLI|API|Process|Thread|Module|ModuleMap|Memory|Interceptor|Stalker|NativePointer|NativeFunction|NativeCallback|Int64|UInt64|CModule|RustModule|Script|Socket|SqliteDatabase|ApiResolver|DebugSymbol|X86Writer|Arm64Writer|ArmWriter|ThumbWriter|Instruction)\b')
TITLES = {
    'installation': '安装指南', 'quickstart': '快速入门', 'android': 'Android 使用教程',
    'functions': '函数操作入门', 'messages': '脚本消息通信', 'javascript-api': 'JavaScript API 参考',
}
FILENAMES = {
    'installation': '安装指南.md', 'quickstart': '快速入门.md', 'android': 'Android使用教程.md',
    'functions': '函数操作入门.md', 'messages': '脚本消息通信.md', 'javascript-api': 'JavaScriptAPI参考.md',
}


def protect(text):
    protected = []
    def store(match):
        token = f'__FRIDA_{len(protected):06d}__'
        protected.append(match.group())
        return token
    text = FENCE.sub(store, text)
    text = INLINE.sub(store, text)
    text = DESTINATIONS.sub(store, text)
    text = re.sub(r'<[^>\n]+>', store, text)
    text = NAMES.sub(store, text)
    return text, protected


def restore(text, protected):
    expected = collections.Counter(f'__FRIDA_{index:06d}__' for index in range(len(protected)))
    assert collections.Counter(TOKEN.findall(text)) == expected, 'Protected token missing or duplicated'
    return TOKEN.sub(lambda match: protected[int(re.search(r'\d+', match.group()).group())], text)


def chunks(text, limit=2300):
    result = []
    while len(text) > limit:
        split = max(text.rfind('\n\n', 0, limit), text.rfind('\n', 0, limit))
        if split < limit // 3:
            split = text.rfind(' ', 0, limit)
        if split < 1:
            split = limit
        # Never split a protected identifier.
        for match in TOKEN.finditer(text):
            if match.start() < split < match.end():
                split = match.start()
                break
            if match.start() > split:
                break
        result.append(text[:split])
        text = text[split:]
    if text:
        result.append(text)
    return result


def translate_chunk(text):
    if not re.search(r'[A-Za-z]{2}', TOKEN.sub('', text)):
        return text
    cache = WORK / 'cache' / f'{archiver.digest(text.encode())}.json'
    if cache.exists():
        cached = json.loads(cache.read_text(encoding='utf-8'))
        assert cached['source'] == text
        return cached['translation']
    address = 'https://translate.googleapis.com/translate_a/single?' + urllib.parse.urlencode({
        'client': 'gtx', 'sl': 'en', 'tl': 'zh-CN', 'dt': 't', 'q': text,
    })
    failure = None
    for attempt in range(4):
        try:
            request = urllib.request.Request(address, headers=archiver.HEADERS)
            with urllib.request.urlopen(request, timeout=40) as response:
                data = json.load(response)
            translated = ''.join(part[0] for part in data[0] if part and part[0])
            # Translation occasionally adds spaces inside placeholder delimiters.
            translated = re.sub(r'__\s*FRIDA\s*_\s*(\d{6})\s*__', r'__FRIDA_\1__', translated, flags=re.I)
            translated = re.sub(r'__[^_\s]{1,24}_\s*(\d{6})\s*__', r'__FRIDA_\1__', translated)
            assert collections.Counter(TOKEN.findall(translated)) == collections.Counter(TOKEN.findall(text)), 'Translation altered an identifier'
            assert re.search(r'[\u4e00-\u9fff]', translated), 'No Chinese output'
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps({'source': text, 'translation': translated}, ensure_ascii=False), encoding='utf-8')
            return translated
        except Exception as error:
            failure = error
            time.sleep(1 + attempt * 2)
    raise failure


def verify_preservation(original, translated):
    assert FENCE.findall(original) == FENCE.findall(translated), 'Code blocks changed'
    before = INLINE.findall(FENCE.sub('', original))
    after = INLINE.findall(FENCE.sub('', translated))
    assert collections.Counter(before) == collections.Counter(after), 'Inline code changed'
    before_urls = re.findall(r'https?://[^\s<>)]+', original)
    after_urls = re.findall(r'https?://[^\s<>)]+', translated)
    assert collections.Counter(before_urls) == collections.Counter(after_urls), 'URLs changed'


def add_anchors(text):
    # Existing English table-of-contents fragments remain valid in the Chinese pages.
    def anchor(match):
        label = re.sub(r'[`*_]', '', match.group(2)).lower()
        slug = re.sub(r'[^\w\- ]', '', label).replace(' ', '-')
        return f'<span id="{slug}"></span>\n\n{match.group()}'
    # Do not inspect or rewrite any fenced code as headings.
    result, position = [], 0
    for fence in FENCE.finditer(text):
        result.append(re.sub(r'^(#{1,6}) (.+)$', anchor, text[position:fence.start()], flags=re.M))
        result.append(fence.group())
        position = fence.end()
    result.append(re.sub(r'^(#{1,6}) (.+)$', anchor, text[position:], flags=re.M))
    return ''.join(result)


def polish(text, slug):
    # Reviewed wording fixes; these replacements never touch code examples.
    text = text.replace('运行示例.py\n编写脚本并观看魔术', '运行 example.py 脚本，观察执行结果')
    if slug == 'installation':
        text = text.replace(
            '安装 Frida 并准备就绪只需几分钟。如果它\n一旦变得令人讨厌，请[提交一份\n问题](https://github.com/frida/frida-website/issues/new)（或提交拉取请求）\n描述您遇到的问题以及我们如何使该过程变得更容易。',
            '安装并配置 Frida 通常只需要几分钟。如果安装过程遇到困难，请[提交问题](https://github.com/frida/frida-website/issues/new)（或提交拉取请求），说明遇到的问题，以及你认为可以如何改进安装流程。')
        text = text.replace(
            '安装 Frida 的 CLI 工具既简单又直接，但有一些\n在开始之前，您需要确保您的系统具备这些要求。',
            '安装 Frida 的 CLI 工具很简单，但开始之前需要确认系统满足以下要求。')
        text = text.replace(
            '如果您在安装 Frida 时遇到问题，请查看[故障排除](https://frida.re/docs/troubleshooting/) 页面或\n[报告问题](https://github.com/frida/frida-website/issues/new) 所以\nFrida 社区可以改善每个人的体验。',
            '如果安装过程中遇到问题，请查阅[故障排除](https://frida.re/docs/troubleshooting/)页面，或[报告问题](https://github.com/frida/frida-website/issues/new)，帮助 Frida 社区改进安装体验。')
        text = text.replace('只需让它坐下来等待输入即可。在 Windows 上您可能想要使用\n`notepad.exe`。',
            '保持该进程运行，等待输入即可。在 Windows 上可以使用 `notepad.exe`。')
        text = text.replace('启用 ptracing 非子进程。', '以允许使用 ptrace 跟踪非子进程。')
    return text


def main():
    WORK.mkdir(exist_ok=True)
    report_path = archiver.ROOT / '参考文章下载结果.json'
    report = json.loads(report_path.read_text(encoding='utf-8'))
    documents = [item for item in report['articles'] if item['url'].startswith('https://frida.re/')]
    assert len(documents) == 6
    original_hashes = {item['file']: archiver.digest((archiver.ROOT / item['file']).read_bytes()) for item in documents}
    prepared, jobs = [], []
    for item in documents:
        source = (archiver.ROOT / item['file']).read_text(encoding='utf-8')
        # The unmodified Markdown copy remains the authoritative English original.
        protected_text, values = protect(add_anchors(source))
        parts = chunks(protected_text)
        prepared.append((item, source, values, len(parts)))
        jobs.extend(parts)
    print(f'Translating {len(documents)} documents in {len(jobs)} protected chunks', flush=True)
    translations = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for result in pool.map(translate_chunk, jobs):
            source_part = jobs[len(translations)]
            if source_part.strip():
                leading = re.match(r'^\s*', source_part).group()
                trailing = re.search(r'\s*$', source_part).group()
                result = leading + result.strip() + trailing
            translations.append(result)
            if len(translations) % 10 == 0:
                print(f'Translated {len(translations)}/{len(jobs)} chunks', flush=True)
    offset = 0
    translated_documents = []
    note_relative = Path('Private/安卓逆向/frida 使用方法.md')
    original_note = PROJECT / 'content' / note_relative
    local_note = archiver.ROOT / note_relative
    local_folder = local_note.parent / 'Frida中文参考'
    original_folder = original_note.parent / 'Frida中文参考'
    local_folder.mkdir(exist_ok=True)
    original_folder.mkdir(exist_ok=True)
    for item, source, values, count in prepared:
        translated = restore(''.join(translations[offset:offset + count]), values)
        offset += count
        verify_preservation(source, translated)
        slug = item['url'].rstrip('/').split('/')[-1]
        title = TITLES[slug]
        translated = polish(translated, slug)
        verify_preservation(source, translated)
        translated = translated.replace('译文：<https://frida.re/', '原文：<https://frida.re/')
        translated = re.sub(r'^# .+$', f'# Frida {title}（中文参考译本）', translated, count=1, flags=re.M)
        note = '> 译注：正文采用机器辅助翻译，代码、命令、API 名称及链接保持原样；技术细节请与保留的英文原文对照。\n\n'
        translated = translated.replace('\n\n---\n\n', '\n\n' + note + '---\n\n', 1)
        english_name = Path(item['file']).name
        translated += f'\n\n---\n\n[查看英文原文]({english_name})\n'
        zh_path = archiver.ARTICLES / f'{item["key"]}.zh-CN.md'
        zh_path.write_text(translated, encoding='utf-8')
        # Keep browser-readable translated articles alongside the original HTML copies.
        browser = markdown.markdown(translated, extensions=['fenced_code', 'tables'])
        soup = archiver.BeautifulSoup(browser, 'html.parser')
        for image in soup.select('img[src]'):
            if image['src'].startswith('assets/'):
                image['src'] = '../' + image['src']
        for link in soup.select('a[href]'):
            if re.fullmatch(r'[a-f0-9]{20}\.md', link['href']):
                link['href'] = link['href'][:-3] + '.html'
        page = '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        page += f'<title>Frida {html.escape(title)}（中文）</title><style>{archiver.CSS}</style><body>{soup}</body></html>'
        zh_html = archiver.ARTICLES / 'html' / f'{item["key"]}.zh-CN.html'
        zh_html.write_text(page, encoding='utf-8')
        for folder in (local_folder, original_folder):
            local_text = translated.replace(f']({english_name})', f']({item["url"]})')
            (folder / FILENAMES[slug]).write_text(local_text, encoding='utf-8')
            for image_file in re.findall(r'!\[[^\]]*\]\((assets/[^)]+)\)', translated):
                target = folder / image_file
                target.parent.mkdir(exist_ok=True)
                shutil.copyfile(archiver.ARTICLES / image_file, target)
        item['chineseFile'] = zh_path.relative_to(archiver.ROOT).as_posix()
        item['chineseSha256'] = archiver.digest(zh_path.read_bytes())
        translated_documents.append({'source': item['file'], 'translated': item['chineseFile'],
            'title': title, 'characters': len(translated), 'codeBlocksPreserved': len(FENCE.findall(source)),
            'sha256': item['chineseSha256']})

    for path in (original_note, local_note):
        backup = WORK / ('original-note-before.md' if path == original_note else 'local-note-before.md')
        if not backup.exists():
            shutil.copyfile(path, backup)
        old = path.read_text(encoding='utf-8')
        for item in documents:
            slug = item['url'].rstrip('/').split('/')[-1]
            original_link = f']({item["url"]})：'
            local_link = f'](../../_reference-articles/{item["key"]}.md)：'
            replacement = f'](./Frida中文参考/{FILENAMES[slug]})：'
            old = old.replace(original_link, replacement).replace(local_link, replacement)
        old = old.replace('以下均为 Frida 官方文档，', '以下提供 Frida 官方文档的中文参考译本（含保留的英文原文），')
        path.write_text(old, encoding='utf-8')
        for link in re.findall(r'\]\((\./Frida中文参考/[^)]+)\)', old):
            assert (path.parent / link).is_file(), link
        assert len(re.findall(r'\]\(\./Frida中文参考/', old)) == 6

    index = archiver.ARTICLES / 'index.md'
    contents = index.read_text(encoding='utf-8')
    for item in documents:
        contents = contents.replace(f']({item["key"]}.md)', f'（中文）]({item["key"]}.zh-CN.md)')
    index.write_text(contents, encoding='utf-8')
    index_html = archiver.ARTICLES / 'index.html'
    contents = index_html.read_text(encoding='utf-8')
    for item in documents:
        contents = contents.replace(f'href="html/{item["key"]}.html"', f'href="html/{item["key"]}.zh-CN.html"')
    index_html.write_text(contents, encoding='utf-8')
    for filename, expected in original_hashes.items():
        assert archiver.digest((archiver.ROOT / filename).read_bytes()) == expected, filename
    report['chineseTranslations'] = translated_documents
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    (archiver.WORK / 'manifest.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    archive, entries = archiver.archive()
    with archiver.zipfile.ZipFile(archive) as bundle:
        assert bundle.testzip() is None
        for item in translated_documents:
            assert bundle.read(f'{archiver.ROOT.name}/{item["translated"]}') == (archiver.ROOT / item['translated']).read_bytes()
        assert bundle.read(f'{archiver.ROOT.name}/{note_relative.as_posix()}') == local_note.read_bytes()
    validation = {'translatedDocuments': 6, 'codeAndInlineIdentifiersPreserved': True,
        'englishOriginalsPreserved': True, 'noteLinksVerified': 12, 'archiveCrcVerified': True,
        'originalNote': str(original_note), 'chineseDirectory': str(original_folder),
        'archive': str(archive), 'archiveFiles': entries, 'archiveSha256': archiver.digest(archive.read_bytes()),
        'documents': translated_documents}
    (WORK / 'validation.json').write_text(json.dumps(validation, ensure_ascii=False, indent=2), encoding='utf-8')
    assert json.loads((WORK / 'validation.json').read_text(encoding='utf-8')) == validation
    print(json.dumps(validation, ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__':
    main()
