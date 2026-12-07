import importlib.util
import io
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('localizer', Path(__file__).with_name('localize-reference-articles.py'))
localizer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(localizer)


class ArchiveTests(unittest.TestCase):
    def test_body_extraction_ignores_scripts_and_event_handlers(self):
        markup = '<html><h1>示例文章</h1><nav>菜单</nav><article><p onclick="alert(1)">' + '正文内容' * 80 + '</p><script>alert(1)</script></article></html>'
        title, article = localizer.extract_article(markup, 'https://example.com/article')
        self.assertEqual(title, '示例文章')
        self.assertNotIn('script', str(article))
        self.assertNotIn('onclick', str(article))

    def test_challenge_page_is_not_a_downloaded_article(self):
        with self.assertRaises(ValueError):
            localizer.extract_article('<html><title>环境异常</title><p>请验证</p></html>', 'https://example.com/')

    def test_only_public_http_links(self):
        for url in ['file:///etc/passwd', 'http://localhost/x', 'http://127.0.0.1/x', 'http://10.0.0.1/x']:
            self.assertFalse(localizer.public_url(url))
        self.assertTrue(localizer.public_url('https://example.com/article'))

    def test_png_webp_preserves_pixels(self):
        image = localizer.Image.new('RGBA', (13, 7), (20, 50, 80, 120))
        original = io.BytesIO()
        image.save(original, format='PNG')
        converted, extension = localizer.convert_image(original.getvalue())
        self.assertEqual(extension, '.webp')
        self.assertEqual(localizer.Image.open(io.BytesIO(converted)).tobytes(), image.tobytes())

    def test_relative_paths(self):
        self.assertEqual(localizer.os_relative(Path('D:/vault/_reference-articles/a.md'), Path('D:/vault/Public/notes')), '../../_reference-articles/a.md')

    def test_citations_remain_clickable(self):
        text = '[https://example.com/a](https://example.com/a) 裸链接 https://example.com/a'
        changed, count = localizer.replace_citation(text, 'https://example.com/a', '../a.md', '文章')
        self.assertEqual(changed, '[文章](../a.md) 裸链接 [文章](../a.md)')
        self.assertEqual(count, 3)


if __name__ == '__main__':
    unittest.main()
