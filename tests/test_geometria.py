"""Regressões da identificação independente de paleta, sem captura real."""
import unittest
from unittest.mock import patch

import numpy as np

import fisch
import simulador_visual as visual


class Geometria(unittest.TestCase):
    def setUp(self):
        presets = {"custom:A": dict(rgb=[240]*3, tol=3, end=None, shapes=True)}
        self.enterContext(patch.object(fisch, "CFG", dict(fisch.DEFAULTS, rod="general", presets=presets)))
        # Trilho, controle e peixe têm brilho médio igual.
        self.palette = np.array([[18, 25, 26], [110, 40, 70], [40, 70, 110], [70, 110, 40]])

    def frame(self, x=403, fish=340, width=100, palette=None):
        return visual.scene(x, fish, width, 32, 8, self.palette if palette is None else palette, 1, 0)

    def test_paleta_e_largura_mudam_sem_mudar_altura(self):
        for rod in ("general", "merlin", "normal", "custom:A"):
            fisch.CFG["rod"] = rod
            read = fisch.reel_reader(fisch.PrecisionController())
            for i, (width, fish) in enumerate([(240, 400), (36, 644), (80, 130), (150, 408)]):
                with self.subTest(rod=rod, i=i):
                    image = self.frame(400+i, fish, width, np.roll(self.palette, i, axis=1))
                    d = read(image, i/90)
                    self.assertAlmostEqual(d["bar_c"], 399.5+i)
                    self.assertEqual(d["bar_r"]-d["bar_l"]+1, width)
                    self.assertAlmostEqual(d["fish_x"], fish-.5)

    def test_oclusao_exige_memoria_e_expira(self):
        read = fisch.reel_reader(fisch.PrecisionController())
        self.assertIsNotNone(read(self.frame(), 0))
        hidden = self.frame(fish=453)
        d = read(hidden, .01)
        self.assertEqual(d["source"], "partial")
        self.assertAlmostEqual(d["bar_c"], 402.5)
        for i in range(2, 19):
            d = read(hidden, i/100)
        self.assertIsNone(d)
        self.assertIsNone(fisch.skins.geometry(hidden))

    def test_sem_marcador_e_sem_trilho(self):
        no_fish = self.frame()
        no_fish[:,336:344] = no_fish[:,326:334]
        self.assertIsNone(fisch.skins.geometry(no_fish))
        no_track = self.frame(fish=403)
        no_track[:,:353] = no_track[:,0:1]
        no_track[:,453:] = no_track[:,0:1]
        self.assertIsNone(fisch.skins.geometry(no_track))

    def test_preserva_preset_estrito(self):
        fisch.CFG["rod"] = "custom:A"
        fisch.CFG["presets"]["custom:A"]["shapes"] = False
        self.assertIsNone(fisch.detect(self.frame()))
        self.assertIsNone(fisch.reel_reader(fisch.PrecisionController())(self.frame(), 0))

    def test_ruido_e_confirmacao_do_reel(self):
        from threading import Event
        from unittest.mock import Mock
        rng = np.random.default_rng(42)
        frames = []
        for pos in (333, 620, 280):
            img = self.frame(fish=pos).astype(int)
            frames.append(np.clip(img+rng.integers(-9, 10, img.shape), 0, 255).astype("u1"))
        screen = Mock()
        screen.grab_region.side_effect = frames[1:]
        first = fisch.detect(frames[0])
        self.assertTrue(fisch.confirm_reel(screen, Event(), first, tracking=True))
        self.assertFalse(fisch.confirm_reel(screen, Event(), None))

    def test_cenario_gerado(self):
        result = visual.run(seed=304, reels=3, frames=50)
        self.assertLessEqual(result["wrong"]+result["lost"], 5)
