"""Testa os contornos sem depender de capturas privadas ou de dispositivos."""
import os
import unittest
from copy import deepcopy
from unittest.mock import patch
import numpy as np

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import fisch
import hud


def scene(left=212, width=255, fish=572, marker=(48, 185, 244)):
    a = np.zeros((96, 820, 3), np.uint8)
    a[28:60, 21:799] = (50, 35, 88)
    a[24:64, left:left+width] = np.linspace((172, 122, 210), (57, 241, 106), width)
    if fish:
        a[12:76, fish-4:fish+4] = marker
    a[83:93, 200:620] = 245
    return a


class Skins(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(fisch, "CFG", dict(deepcopy(fisch.DEFAULTS), rod="general")))

    def test_marcador_independente_da_barra(self):
        for left, width, fish in [(212, 255, 572), (300, 220, 347), (103, 98, 151),
                                  (470, 73, 204), (185, 195, 727)]:
            for tracking in (False, True):
                d = fisch.detect(scene(left, width, fish), tracking=tracking)
                self.assertIsNotNone(d)
                self.assertAlmostEqual(d["fish_x"], fish, delta=2)
                self.assertAlmostEqual(d["bar_l"], left, delta=3)
                self.assertAlmostEqual(d["bar_r"], left+width-1, delta=3)

    def test_reflexo_metalico_sem_borda_inferior(self):
        # O degradê termina no mesmo tom que o fundo.
        a = np.full((106, 806, 3), 15, np.uint8)
        profile = np.interp(np.arange(48), [0, 3, 8, 20, 33, 47],
                            [100, 105, 85, 135, 72, 15])
        a[30:78, 230:570] = profile[:, None, None]
        p = dict(shapes=True, rgb=[241]*3, tol=20, end=None)
        for detect in (fisch.detect, lambda frame: fisch.detect_preset(frame, p)):
            self.assertIsNone(detect(a))
            for x in (112, 401, 670):
                frame = a.copy()
                frame[15:91, x-4:x+4] = 195
                result = detect(frame)
                self.assertAlmostEqual(result["fish_x"], x, delta=2)
                self.assertAlmostEqual(result["bar_c"], 400, delta=3)

    def test_sem_marcador(self):
        for a in (scene(fish=None), np.zeros((81, 806, 3), np.uint8),
                  np.random.default_rng(42).integers(0, 256, (81, 806, 3), dtype=np.uint8)):
            d = fisch.detect(a)
            self.assertTrue(d is None or d["fish_x"] is None)

    def test_perfil_antigo_e_opcao_contornos(self):
        p = dict(rgb=[244]*3, end=None, tol=5)
        fisch.CFG.update(rod="custom:A", presets={"custom:A":p})
        self.assertIsNone(fisch.detect(scene()))
        p["shapes"] = True
        hud.validate_presets(fisch.CFG["presets"])
        self.assertAlmostEqual(fisch.detect(scene())["fish_x"], 572, delta=2)

    def test_cor_independente_do_marcador(self):
        p = dict(rgb=[208, 50, 142], end=None, tol=0, fish_rgb=[48, 185, 241], fish_tol=3)
        fisch.CFG.update(rod="custom:A", presets={"custom:A":p})
        hud.validate_presets(fisch.CFG["presets"])
        a = scene()
        a[24:64, 212:467] = p["rgb"]
        self.assertAlmostEqual(fisch.detect(a)["fish_x"], 571.5)
        p["fish_tol"] = 2
        self.assertIsNone(fisch.detect(a))
        for key, value in (("fish_tol", -1), ("fish_rgb", [0, 0, 300]), ("shapes", "yes")):
            with self.assertRaises(ValueError):
                hud.validate_presets({"custom:A": dict(p, **{key:value})})

    def test_pontas_e_barra_estreita(self):
        for left, width in ((21, 238), (541, 258), (52, 32)):
            d = fisch.detect(scene(left, width, 440))
            self.assertIsNotNone(d)
            self.assertAlmostEqual(d["bar_c"], left+(width-1)/2, delta=2)

    def test_area_ampliada_so_para_skins_sem_calibracao(self):
        usual = fisch.CFG["reel_region"]
        self.assertGreater(fisch.capture_region()[3], usual[3])
        for rod in ("merlin", "normal"):
            fisch.CFG["rod"] = rod
            self.assertEqual(fisch.capture_region(), usual)
        area = [.1, .3, .5, .14]
        self.assertEqual(fisch.preset_region(dict(shapes=True, reel_region=area)), area)


class Editor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = hud.W.QApplication.instance() or hud.W.QApplication([])

    def test_previa_e_persistencia(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from PyQt6.QtTest import QTest
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(hud.evdev, "list_devices", return_value=[]))
        self.enterContext(patch.multiple(fisch, report=None, CFG=deepcopy(fisch.DEFAULTS),
                                         SETTINGS=Path(directory)/"test.json"))
        window = hud.Window(fisch)
        self.addCleanup(window.close)
        editor = hud.PresetEditor(window)
        editor.name.setText("Coral")
        self.assertTrue(editor.shapes.isChecked())
        preview = hud.SkinPreview(editor, scene())
        self.assertAlmostEqual(preview.result["fish_x"], 572, delta=2)
        preview.target.setCurrentIndex(2)
        QTest.mouseClick(preview.picture, hud.C.Qt.MouseButton.LeftButton,
                         pos=hud.C.QPoint(round(572*preview.picture.width()/820), preview.picture.height()//2))
        self.assertEqual(editor.marker.rgb(), [48, 185, 244])
        preview.close()
        editor.marker_tol.setValue(6)
        editor.save()
        fisch.CFG.update(deepcopy(fisch.DEFAULTS))
        hud.load_settings(fisch)
        self.assertEqual(fisch.CFG["rod"], "custom:Coral")
        reopened = hud.PresetEditor(window, "custom:Coral")
        self.assertTrue(reopened.shapes.isChecked() and reopened.custom_marker.isChecked())
        self.assertEqual(reopened.marker.rgb(), [48, 185, 244])
        self.assertEqual(reopened.marker_tol.value(), 6)
        self.assertIsNotNone(fisch.detect(scene()))
        reopened.reject()
