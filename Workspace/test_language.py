"""Interface language: the dictionary, the page and the runtime that applies it."""
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

import headless
import language

HERE = Path(__file__).resolve().parent


class Language(unittest.TestCase):
    def setUp(self):
        saved = language._file, language._choice
        self.addCleanup(lambda: (setattr(language, '_file', saved[0]), setattr(language, '_choice', saved[1])))
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        language.load(self.folder)

    def run_js(self, code, words='zh'):
        """Run a snippet with the same two scripts the page loads first."""
        language.choose(words)
        page = "globalThis.document={documentElement:{lang:'%s'}};" % ('zh-CN' if words == 'zh' else 'en')
        source = page + language.script().decode('utf8') + (HERE / 'language.js').read_text('utf8') + \
            ';process.stdout.write(JSON.stringify((()=>{' + code + '})()))'
        done = subprocess.run([str(headless.NODE), '-'], input=source.encode('utf8'), capture_output=True, timeout=20)
        self.assertEqual(done.returncode, 0, done.stderr.decode('utf8', 'replace'))
        return json.loads(done.stdout.decode('utf8'))

    def test_translations_only_use_values_from_their_key(self):
        slots = lambda text: set(re.findall(r'\{(\d+)\}', text))
        for key, text in language.chinese().items():
            self.assertTrue(text.strip(), key)
            self.assertLessEqual(slots(text), slots(key), key)

    def test_every_marked_phrase_has_a_translation(self):
        words = language.chinese()
        for path in HERE.glob('*.js'):
            if path.name == 'language.js':
                continue
            for quoted in re.findall(r"\bsay\('((?:[^'\\]|\\.)*)'\)", path.read_text('utf8')):
                self.assertIn(' '.join(quoted.split()), words, path.name)
        for name in ('alerts.py', 'tray.py', 'git_review.py', 'squad.py', 'persist.py'):
            for quoted in re.findall(r"say\('([^']+)'", (HERE / name).read_text('utf8')):
                self.assertIn(quoted.replace('\\n', '\n'), words, name)

    def test_lookup_ids_stay_in_english(self):
        # Labels are translated. The ids and values that code compares are not.
        for path in HERE.glob('*.js'):
            text = path.read_text('utf8')
            self.assertNotRegex(text, r"\[say\('[a-z]|[=!]==?say\(|say\([^)]*\)[=!]==|value=\"\$\{say", path.name)

    def test_choice_is_kept_and_checked(self):
        self.assertEqual(language.choice(), 'auto')
        language.choose('zh')
        language.load(self.folder)
        self.assertEqual((language.choice(), language.current()), ('zh', 'zh'))
        self.assertEqual(language.say('{0} needs permission', 'Builder'), 'Builder需要权限')
        with self.assertRaises(ValueError):
            language.choose('fr')
        (self.folder / 'language.json').write_text('[]', encoding='utf8')
        language.load(self.folder)
        self.assertEqual(language.choice(), 'auto')

    def test_page_is_translated_before_it_is_sent(self):
        source = (HERE / 'index.html').read_text('utf8')
        language.choose('en')
        self.assertEqual(language.page(source), source.replace('<html lang="en"', '<html lang="en" data-language="en"', 1))
        self.assertEqual(language.script(), b'const phrases={};')
        language.choose('zh')
        page = language.page(source)
        self.assertIn('<html lang="zh-CN" data-language="zh"', page)
        self.assertIn('>大厅<', page)
        # Markup and hooks are untouched. Only words change.
        tags = lambda text: re.findall(r'<(\w+)|(?:id|data-action|data-icon|src)="([^"]*)"', text)
        self.assertEqual(tags(page), tags(source))
        self.assertIn('Asterhall · Hall</title>', page)       # The launcher finds the window by this prefix.

    def test_templates_reorder_words_and_leave_values_alone(self):
        result = self.run_js(r"""
            const name='<i>Retry</i>',n=3;
            return [say`<b title="Retry ${name}’s plan">${name}</b>`,say`${n} selected`,say`Untranslated ${n} phrase`,say`<p>Cancel</p>`]""")
        self.assertEqual(result, ['<b title="重试<i>Retry</i>的规划"><i>Retry</i></b>', '已选 3 字', 'Untranslated 3 phrase', '<p>取消</p>'])

    def test_server_sentences_are_matched_part_by_part(self):
        result = self.run_js("""return [say('Waiting · step 2/3'),say('Builder · error'),say('Builder is busy. Open questions wait on the project desk.'),
            say('The relay was stopped. Not started: Scout. Earlier edits stay in the project.'),say('A note from an agent'),count(1,'open task')]""")
        self.assertEqual(result, ['等待中 · 第 2/3 步', 'Builder · 出错', 'Builder正忙。未解决的问题留在项目案头。',
                                  '接力已停止。未开始：Scout。之前的修改保留在项目中。', 'A note from an agent', '1 项未完成任务'])

    def test_english_is_returned_unchanged(self):
        result = self.run_js("return [say`<b>Retry ${1}</b>`,say('Working'),count(1,'open task'),count(2,'open task'),locale===undefined]", 'en')
        self.assertEqual(result, ['<b>Retry 1</b>', 'Working', '1 open task', '2 open tasks', True])

    def test_code_does_not_compare_translated_names(self):
        """Room and theme names change with the language, so code must compare their keys."""
        phrases = json.loads((HERE / 'chinese.json').read_text(encoding='utf8'))
        for file in HERE.glob('*.js'):
            for name in re.findall(r"""\.name\s*[!=]==?\s*['"]([^'"]+)""", file.read_text(encoding='utf8')):
                self.assertNotIn(name, phrases, f'{file.name} compares the displayed name {name}')


if __name__ == '__main__':
    unittest.main()
