"""Themes: readability, storage, undo, team lines, the local endpoint and the first page."""
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

import collab
import mail
import packets
import peer
import signals
import themes

ROOT = Path(__file__).resolve().parent
MINT = dict(name='Mint Tea', colors=dict(ground='#10201c', panel='#18302a', text='#eef6f1', accent='#e2c98c', good='#8edcb5', alert='#f3a18d'))


class Themes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        store = patch.object(themes, 'STORE', Path(self.tmp.name) / 'data/themes.json')
        store.start()
        self.addCleanup(store.stop)

    def test_built_in_themes_are_readable(self):
        self.assertGreaterEqual(len(themes.SHIPPED), 12)
        self.assertEqual({t['scheme'] for t in themes.SHIPPED}, {'dark', 'light'})
        for shipped, written in zip(themes.SHIPPED, themes.BUILT_IN):
            with self.subTest(shipped['id']):
                self.assertEqual(shipped['colors'], written['colors'], 'A built-in theme should not need corrections')
                c = shipped['colors']
                quiet = themes.mix(c['text'], c['ground'], .66 if shipped['scheme'] == 'light' else .58)
                for ground in (c['ground'], c['panel']):
                    self.assertGreaterEqual(themes.contrast(c['text'], ground), 9)
                    self.assertGreaterEqual(themes.contrast(quiet, ground), 4)
                    for key in ('accent', 'good', 'alert'):
                        self.assertGreaterEqual(themes.contrast(c[key], ground), 4.5, key)
                self.assertGreaterEqual(themes.contrast(shipped['ink'], c['accent']), 4.5)

    def test_any_colors_become_readable(self):
        grid = ['#000000', '#777777', '#ffffff', '#ff0000', '#00ff00', '#0000ff', '#ffff00']
        for ground in grid:
            for ink in grid:
                theme, moved = themes.check(dict(name='Any', colors=dict(ground=ground, panel=ground, text=ink, accent=ink, good=ink, alert=ink)))
                c = theme['colors']
                self.assertNotEqual(c['ground'], c['panel'])
                self.assertGreaterEqual(min(themes.contrast(c['text'], c[k]) for k in ('ground', 'panel')), 8.9, (ground, ink))
                self.assertGreaterEqual(min(themes.contrast(c['accent'], c[k]) for k in ('ground', 'panel')), 4.5, (ground, ink))
                self.assertGreaterEqual(themes.contrast(theme['ink'], c['accent']), 4.5, (ground, ink))
                self.assertTrue(all(c[k] == v['used'] for k, v in moved.items()))

    def test_bad_themes_are_refused(self):
        for change in (dict(name=''), dict(name='<b>'), dict(colors={}), dict(colors=dict(MINT['colors'], text='red')), dict(weather='fog'),
                       dict(palace=dict(sky=['#000000'])), dict(palace=dict(wall='url(x)')), dict(css='x'), dict(note='a"b')):
            with self.subTest(change), self.assertRaises(ValueError):
                themes.check(dict(MINT, **change))
        with self.assertRaises(ValueError):
            themes.change(dict(do='create', theme=dict(MINT, name='jade court')))
        self.assertFalse(themes.STORE.exists())

    def test_use_create_undo_delete(self):
        self.assertEqual(themes.current()['id'], 'moonlit-brass')
        themes.change(dict(do='use', theme='Jade Court'))
        made = themes.change(dict(do='create', theme=MINT), by=2)['theme']
        self.assertEqual((themes.view()['theme']['id'], themes.view()['by'], made['scheme']), ('mint-tea', 2, 'dark'))
        # The same name edits the theme. Undo brings back the earlier version, then undoes the undo.
        themes.change(dict(do='create', theme=dict(MINT, weather='rain')))
        self.assertEqual(len([t for t in themes.listing()['themes'] if t['id'] == 'mint-tea']), 1)
        self.assertEqual(themes.change(dict(do='undo'))['theme']['weather'], 'none')
        self.assertEqual(themes.change(dict(do='undo'))['theme']['weather'], 'rain')
        with self.assertRaises(ValueError):
            themes.change(dict(do='delete', theme='jade-court'))
        themes.change(dict(do='delete', theme='mint-tea'))
        self.assertEqual(themes.current()['id'], 'moonlit-brass')
        self.assertNotIn('mint-tea', [t['id'] for t in themes.listing()['themes']])

    def test_names_without_latin_letters(self):
        first = themes.change(dict(do='create', theme=dict(MINT, name='雨后竹林')))['theme']['id']
        second = themes.change(dict(do='create', theme=dict(MINT, name='秋水')))['theme']['id']
        self.assertNotEqual(first, second)
        self.assertEqual(themes.change(dict(do='use', theme='雨后竹林'))['theme']['id'], first)
        self.assertEqual(themes.change(dict(do='use', theme='午夜黄铜' if themes._local('Moonlit Brass') == '午夜黄铜' else themes._local('Moonlit Brass')))['theme']['id'], 'moonlit-brass')

    def test_damaged_store_falls_back(self):
        themes.STORE.parent.mkdir()
        themes.STORE.write_text('{"custom": [1], "current": 5', 'utf8')
        self.assertEqual(themes.current()['id'], 'moonlit-brass')
        themes.change(dict(do='use', theme='graphite'))
        self.assertEqual(themes.current()['id'], 'graphite')

    def test_team_line(self):
        kept, found = signals.extract('Done.\n::theme | ' + json.dumps(MINT))
        self.assertEqual((kept.strip(), found[0]['verb']), ('Done.', 'theme'))
        with patch.object(themes, 'STORE', themes.STORE):
            card, = mail.file(None, found, project='p', thread='t', agent=1, post='x', request='r', team=[0, 1])
            self.assertEqual((card['text'], card['done'], themes.view()['by']), ('Mint Tea', True, 1))
            card, = mail.file(None, signals.extract('::theme | No such theme')[1], project='p', thread='t', agent=1, post='x', request='r', team=[0, 1])
            self.assertFalse(card['done'])
            mail.file(None, signals.extract('::theme | undo')[1], project='p', thread='t', agent=1, post='x', request='r', team=[0, 1])
        self.assertEqual(themes.current()['id'], 'moonlit-brass')

    def test_guide_is_sent_only_when_asked(self):
        for text in ('Give Asterhall a warmer theme', '帮我换个主题', 'try a different color scheme', '把配色改成绿色'):
            self.assertIn('::theme', themes.guide(text))
        for text in ('Fix the login bug', '修复登录问题', '', None):
            self.assertEqual(themes.guide(text), '')

    def test_local_endpoint(self):
        result = peer.transport(dict(op='theme', do='create', theme=MINT))
        self.assertEqual((result['theme']['id'], themes.view()['by']), ('mint-tea', None))
        self.assertIn('mint-tea', [t['id'] for t in peer.transport(dict(op='theme', do='list'))['themes']])
        with self.assertRaises(ValueError):
            peer.transport(dict(op='theme', do='use', theme=None))

    def test_first_page_has_the_theme(self):
        themes.change(dict(do='create', theme=dict(MINT, name="Mint & Co" .replace('&', 'and'), note="It's calm")))
        page = themes.page((ROOT / 'index.html').read_text('utf8'))
        tag = re.search(r'<html[^>]*>', page)[0]
        self.assertIn('data-scheme="dark"', tag)
        self.assertIn('--ground:#10201c', tag)
        self.assertIn('content="#10201c"', page)
        self.assertNotIn('data-look=""', page)
        self.assertEqual(tag.count('<'), 1)


if __name__ == '__main__':
    unittest.main()
