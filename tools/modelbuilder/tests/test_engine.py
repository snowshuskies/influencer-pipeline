import json, os, sys, tempfile, time, unittest
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'app'))


class EngineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.environ['APPDATA'] = os.path.join(self.tmp, 'appdata')
        import engine
        self.engine = engine
        self.events = []
        self.e = engine.Engine(notify=lambda ev, d: self.events.append((ev, d)))
        self.e.settings['portfolios'] = os.path.join(self.tmp, 'Portfolios')

    def test_sliders_cover_the_face(self):
        ids = {s['id'] for s in self.e.sliders}
        self.assertIn('nose/nose-scale-horiz-decr-incr', ids)
        self.assertGreater(len(self.e.sliders), 100)
        for s in self.e.sliders:   # every target a slider can use ships with the app
            for t in s['neg'] + s['pos']:
                self.assertTrue(os.path.exists(os.path.join(self.engine.BLENDER_DIR, 'assets', 'targets', t + '.target.gz')), t)

    def test_symmetric_sliders_move_both_sides(self):
        out = self.engine.catalog.to_targets(self.e.sliders, {'cheek/cheek-bones-decr-incr': 0.4, 'nose/nose-scale-horiz-decr-incr': -0.3})
        self.assertEqual(out['cheek/l-cheek-bones-incr'], 0.4)
        self.assertEqual(out['cheek/r-cheek-bones-incr'], 0.4)
        self.assertEqual(out['nose/nose-scale-horiz-decr'], 0.3)

    def test_create_save_undo(self):
        r = self.e.create_model('Sofia')
        self.assertTrue(r['ok'])
        self.assertFalse(self.e.create_model('Sofia')['ok'])
        spec = r['spec']; spec['sliders'] = {'nose/nose-hump-decr-incr': -0.5}
        time.sleep(1.1); self.e.save_spec(spec)
        saved = json.load(open(os.path.join(self.e.model_dir('Sofia'), 'model_spec.json')))
        self.assertEqual(saved['face'], {'nose/nose-hump-decr': 0.5})
        back = self.e.undo('Sofia')
        self.assertEqual(back['spec']['sliders'], self.engine.catalog.STARTING_FACE)   # back to her starting face
        self.assertEqual([m['folder'] for m in self.e.list_models()], ['Sofia'])

    def test_safe_folder_names(self):
        self.assertEqual(self.engine.safe_name(' Mia: "2" '), 'Mia 2')
        self.assertEqual(self.engine.safe_name('...'), 'New model')

    def test_photo_finish_stops_at_cap(self):
        r = self.e.create_model('Ava')
        d = self.e.model_dir('Ava'); os.makedirs(os.path.join(d, 'renders'))
        for n in ('a', 'b', 'c'):
            open(os.path.join(d, 'renders', n + '.jpg'), 'wb').write(b'x')
        calls = []
        with mock.patch.object(self.engine.secrets_store, 'load', return_value='KEY'), \
             mock.patch.object(self.engine, 'gemini_image', side_effect=lambda *a, **k: calls.append(1) or b'jpg'):
            cap = self.engine.FINISH_PRICE * 2          # approved for 2 pictures only
            self.assertTrue(self.e.finish('Ava', ['a', 'b', 'c'], cap)['ok'])
            for _ in range(100):
                if self.e.job is None: break
                time.sleep(0.05)
        self.assertEqual(len(calls), 2)
        self.assertTrue(any(ev == 'error' and 'cap' in d['text'] for ev, d in self.events))
        self.assertAlmostEqual(self.e.model_costs('Ava'), round(cap, 2), places=2)

    def test_finish_needs_key(self):
        with mock.patch.object(self.engine.secrets_store, 'load', return_value=''):
            self.assertTrue(self.e.finish('x', ['a'], 1)['need_key'])

    def test_quote(self):
        q = self.e.finish_quote('x', ['a', 'b', 'c', 'd'])
        self.assertEqual(q['cap'], round(4 * self.engine.FINISH_PRICE, 2))

    def test_versions(self):
        self.assertTrue(self.engine.newer('1.2.0', '1.1.9'))
        self.assertFalse(self.engine.newer('1.0.0', '1.0.0'))
        self.assertFalse(self.engine.newer('9.0.0', 'dev'))

    def test_portfolio_is_42_shots(self):
        src = open(os.path.join(self.engine.BLENDER_DIR, 'steps', 's6_light_camera.py')).read()
        self.assertIn('assert len(PORTFOLIO) == 42', src)


if __name__ == '__main__':
    unittest.main()


class DescribeTest(unittest.TestCase):
    def test_docs_example(self):
        import describe
        ch, notes = describe.parse('5\'10" blonde with blue eyes, 150 lbs, c cup breasts in heels')
        self.assertAlmostEqual(ch['body.height_m'], 1.778, places=2)
        self.assertAlmostEqual(ch['body.weight'], 0.0, delta=0.05)      # 150 lb at 5'10" is an average build
        self.assertEqual(ch['body.cup'], describe.CUPS['c'])
        self.assertLess(ch['hair.color_melanin'], 0.3)
        self.assertEqual(ch['eyes.iris_rgb'], describe.EYES['blue'])
        self.assertGreater(ch['shoes.heel_cm'], 5)
        self.assertEqual(len(notes), 6, notes)

    def test_metric_and_words(self):
        import describe
        ch, _ = describe.parse('172 cm, 60 kg, brown hair, green eyes, olive skin, freckles, side part, red dress, flats')
        self.assertEqual(ch['body.height_m'], 1.72)
        self.assertLess(ch['body.weight'], 0)
        self.assertGreater(ch['hair.color_melanin'], 0.7)
        self.assertEqual(ch['eyes.iris_rgb'], describe.EYES['green'])
        self.assertEqual(ch['outfit.style'], 'dress')
        self.assertEqual(ch['outfit.color_rgb'], describe.COLOURS['red'])
        self.assertEqual(ch['shoes.heel_cm'], 0)
        self.assertEqual(ch['hair.part'], 'left')

    def test_blonde_shades(self):
        import describe
        dark, notes = describe.parse('dark blonde shoulder length hair')
        light, _ = describe.parse('blonde hair')
        self.assertIn('Dark blonde hair', notes)
        self.assertGreater(dark['hair.color_melanin'], light['hair.color_melanin'])
        self.assertGreater(dark['hair.ash'], light['hair.ash'])

    def test_apply_keeps_old_models_working(self):
        import engine
        spec = json.load(open(os.path.join(engine.BLENDER_DIR, 'example_spec.json')))
        r = engine.Engine(notify=lambda *a: None).describe(spec, 'tall, blonde hair with dark roots, in heels')
        s = r['spec']
        self.assertEqual(s['description'], 'tall, blonde hair with dark roots, in heels')
        self.assertGreater(s['hair']['root_melanin'], s['hair']['color_melanin'])
        self.assertIn('cup', s['body'])
