import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('translator', Path(__file__).with_name('translate-frida-docs.py'))
translator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(translator)


class TranslationTests(unittest.TestCase):
    def test_protection_round_trip(self):
        source = '# JavaScript API\n\nUse `Java.perform()` and [docs](https://frida.re/docs/).\n\n```js\nconsole.log("English");\n```\n'
        protected, values = translator.protect(source)
        self.assertNotIn('console.log', protected)
        self.assertEqual(translator.restore(protected, values), source)

    def test_missing_or_duplicated_token_fails(self):
        text, values = translator.protect('Use `Java.perform()`')
        with self.assertRaises(AssertionError):
            translator.restore(text + translator.TOKEN.search(text).group(), values)

    def test_chunks_preserve_every_character(self):
        source = ('A paragraph __FRIDA_000001__.\n\n' * 50)
        pieces = translator.chunks(source, 100)
        self.assertEqual(''.join(pieces), source)
        for piece in pieces:
            self.assertNotIn('__FRIDA_', translator.TOKEN.sub('', piece))

    def test_translation_keeps_code_and_urls(self):
        original = 'Use `Process.id`. [docs](https://frida.re/docs/)\n\n```js\nconsole.log("unchanged");\n```\n'
        translated = original.replace('Use', '使用').replace('docs', '文档', 1)
        translator.verify_preservation(original, translated)
        with self.assertRaises(AssertionError):
            translator.verify_preservation(original, translated.replace('unchanged', '已修改'))

    def test_heading_anchors_do_not_modify_code(self):
        source = '# Runtime information\n\n```python\n# Not a heading\n```\n'
        anchored = translator.add_anchors(source)
        self.assertIn('id="runtime-information"', anchored)
        self.assertNotIn('id="not-a-heading"', anchored)
        self.assertEqual(translator.FENCE.findall(source), translator.FENCE.findall(anchored))


if __name__ == '__main__':
    unittest.main()
