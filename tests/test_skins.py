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


class Occlusion(unittest.TestCase):
    def test_seta_junto_ao_marcador_nao_corta_a_borda(self):
        self.enterContext(patch.object(fisch, "CFG", deepcopy(fisch.DEFAULTS)))
        img = np.zeros((100, 806, 3), np.uint8)
        img[19:59, 378:681] = 241
        img[7:69, 398:408] = fisch.CFG["fish_rgb"]
        img[23:55, 408:413] = 120
        fisch.CFG["presets"] = {"custom:A": dict(rgb=[241]*3, tol=3, end=None)}
        for rod in ("normal", "general", "merlin", "custom:A"):
            with self.subTest(rod=rod):
                fisch.CFG["rod"] = rod
                d = fisch.detect(img, tracking=True)
                self.assertEqual((d["bar_l"], d["bar_r"]), (378, 680))
                # Sem marcador na lacuna, objetos separados devem continuar separados.
                img[7:69, 398:408] = 0
                img[7:69, 510:520] = fisch.CFG["fish_rgb"]
                self.assertEqual(fisch.detect(img, tracking=True)["bar_l"], 413)
                img[7:69, 510:520] = 0
                img[19:59, 510:520] = 241
                img[7:69, 398:408] = fisch.CFG["fish_rgb"]


class Tracking(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(fisch, "CFG", dict(deepcopy(fisch.DEFAULTS), rod="general")))

    def test_cor_e_largura_mudam_juntas(self):
        fisch.CFG["presets"] = {"custom:X": dict(rgb=[240]*3, tol=5, end=None, shapes=True)}
        for rod in ("general", "normal", "merlin", "custom:X"):
            fisch.CFG["rod"] = rod
            read = fisch.reel_reader(fisch.PrecisionController())
            for i, (width, color) in enumerate([(90, (240,)*3), (236, (255, 10, 12)),
                                                 (36, (91, 104, 35)), (170, (149, 111, 25)),
                                                 (66, (255, 10, 12)), (236, (240,)*3)]):
                img = np.full((96, 806, 3), 31, np.uint8)
                img[24:64, 360-width//2:360+width//2] = color
                fish = 327 if i == 4 else 420
                img[12:76, fish-4:fish+4] = fisch.CFG["fish_rgb"]
                with self.subTest(rod=rod, frame=i):
                    d = read(img, i/60)
                    self.assertIsNotNone(d)
                    self.assertEqual((d["bar_c"], d["bar_r"]-d["bar_l"]+1), (359.5, width))
                    self.assertEqual(d["fish_x"], fish-.5)

    def test_troca_de_cor_sem_trilho_e_com_peixe_cruzando(self):
        fisch.CFG["presets"] = {"custom:X": dict(rgb=[240]*3, tol=5, end=None, shapes=True)}
        for rod in ("general", "normal", "merlin", "custom:X"):
            fisch.CFG["rod"] = rod
            for width in (36, 100, 236):
                read = fisch.reel_reader(fisch.PrecisionController())
                for i in range(45):
                    color = [(240,)*3, (255, 10, 12), (91, 104, 35),
                             (149, 111, 25), (240,)*3][i//9]
                    img = np.zeros((96, 806, 3), np.uint8)
                    x, fish = 360+i, 360+4*i
                    img[24:64, x-width//2:x+width//2] = color
                    img[12:76, fish-4:fish+4] = fisch.CFG["fish_rgb"]
                    with self.subTest(rod=rod, width=width, frame=i):
                        d = read(img, i/60)
                        self.assertIsNotNone(d)
                        self.assertAlmostEqual(d["bar_c"], x-.5, delta=3)
                        self.assertAlmostEqual(d["fish_x"], fish-.5, delta=2)

    def test_troca_de_cor_exige_marcador_e_memoria_recente(self):
        fisch.CFG["rod"] = "merlin"
        read = fisch.reel_reader(fisch.Controller())
        img = np.zeros((96, 806, 3), np.uint8)
        img[24:64, 240:440] = 240
        img[12:76, 338:346] = fisch.CFG["fish_rgb"]
        self.assertIsNotNone(read(img, 0))
        img[:] = 0
        img[24:64, 240:440] = (90, 110, 35)
        self.assertIsNone(read(img, .01))
        img[12:76, 338:346] = fisch.CFG["fish_rgb"]
        self.assertIsNone(read(img, .2))

    def test_contorno_do_peixe_nao_arrasta_a_ponta(self):
        for side in (-1, 1):
            track = fisch.skins.Tracker()
            img = scene()
            initial = dict(bar_l=300, bar_r=380, bar_c=340, fish_x=340)
            track.read(img, 0, lambda _: initial)
            marker = 340 + side*46
            false_edge = dict(bar_l=min(300, marker-6), bar_r=max(380, marker+6),
                              bar_c=340+side*6, fish_x=marker, source="edges")
            with patch.object(track, "_match", return_value=marker), \
                    patch.object(track, "_locate", return_value=false_edge):
                result = track.read(img, .012, lambda _: None)
            self.assertEqual(result["bar_c"], 340)
            self.assertEqual(result["source"], "partial")
            self.assertIsNone(track.read(np.zeros_like(img), .024, lambda _: None))

    def test_expansao_com_ponta_encoberta_exige_marcador(self):
        track = fisch.skins.Tracker()
        track.read(scene(), 0, lambda _: dict(bar_l=320, bar_r=360, bar_c=340, fish_x=340))
        track.outlines = []
        with patch.object(track, "_match", side_effect=[280, None]*3):
            self.assertIsNone(track._locate(scene(), .01, 340, 10, 340))
            d = track._locate(scene(), .02, 340, 10, 403)
            self.assertEqual((d["bar_l"], d["bar_r"]), (280, 400))
            self.assertIsNone(track._locate(scene(), .10, 340, 10, 403))

    def test_memoria_muda_cor_largura_e_posicao(self):
        track = fisch.skins.Tracker()
        first = scene(250, 300, 400)
        track.read(first, 0, fisch.detect)
        # Preserve as duas pontas, troque a paleta e desloque o marcador.
        narrow = scene(363, 80, 0)
        narrow[:, 363:403] = first[:, 250:290]
        narrow[:, 403:443] = first[:, 510:550]
        narrow[12:76, 411:419] = (48, 185, 244)
        result = track.read(narrow[:, :, ::-1], .012, lambda im: None)
        self.assertAlmostEqual(result["bar_c"], 402.5, delta=2)
        self.assertAlmostEqual(result["fish_x"], 415, delta=2)
        self.assertIsNone(track.read(np.zeros_like(first), .025, lambda im: None))

    def test_salto_impossivel_nao_renova_rastreamento(self):
        track = fisch.skins.Tracker()
        track.read(scene(240, 300, 380), 0, fisch.detect)
        jump = scene(550, 160, 635)
        self.assertIsNone(track.read(jump, .008, fisch.detect))
        self.assertAlmostEqual(track.read(jump, .25, fisch.detect)["bar_c"], 629.5, delta=2)

    def test_sem_marcador_nao_reutiliza_peixe(self):
        read = fisch.reel_reader(fisch.PrecisionController())
        self.assertIsNotNone(read(scene(), 0))
        missing = read(scene(fish=0), .01)
        self.assertTrue(missing is None or missing["fish_x"] is None)
        self.assertIsNone(read(None, .02))

    def test_perfil_por_cor_respeita_paleta_e_rejeita_salto(self):
        p = dict(rgb=[208, 50, 142], end=None, tol=0, fish_rgb=[48, 185, 244], fish_tol=3)
        fisch.CFG.update(rod="custom:A", presets={"custom:A": p})
        read = fisch.reel_reader(fisch.Controller())
        first = scene()
        first[24:64, 212:467] = p["rgb"]
        self.assertIsNotNone(read(first, 0))
        self.assertIsNone(read(np.roll(first, 1, 2), .01))
        self.assertIsNone(read(np.roll(first, 100, 1), .02))
        self.assertIsNotNone(read(np.roll(first, 100, 1), .3))

    def test_marcador_da_moldura_nao_substitui_peixe_visivel(self):
        track = fisch.skins.Tracker()
        track.read(scene(250, 300, 400), 0, fisch.detect)
        # O novo preenchimento exige redetecção, mas o marcador não mudou.
        changed = scene(340, 120, 404)
        changed[24:64, 340:460] = 235
        changed[12:76, 400:408] = (48, 185, 244)
        false = dict(bar_l=340, bar_r=459, bar_c=399.5, fish_x=20)
        result = track.read(changed, .01, lambda im: false)
        self.assertAlmostEqual(result["fish_x"], 404, delta=2)


class Alerta(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(fisch, "CFG", dict(deepcopy(fisch.DEFAULTS), rod="general")))

    def frame(self, left=44, width=274, fish=587, color=(87, 42, 40)):
        img = np.full((108, 756, 3), (164, 104, 95), np.uint8)
        img[0:24, 379:395] = 245  # brilho fora do trilho
        img[39:67, 44:730] = (36, 26, 24)
        img[35:71, left:left+width] = color
        if width >= 80:
            img[42:64, left+26:left+34] = 130
            img[42:64, left+width-34:left+width-26] = 130
        if fish is not None:
            img[26:80, fish-3:fish+4] = (67, 75, 91)
        return img

    def test_transicao_e_retorno_nos_dois_sentidos(self):
        fisch.CFG["presets"] = {"custom:A": dict(shapes=True, rgb=[240]*3, end=None, tol=5)}
        for rod in ("general", "normal", "merlin", "custom:A"):
            fisch.CFG["rod"] = rod
            for left, fish in [(44, 587), (456, 118)]:
                reader = fisch.reel_reader(fisch.PrecisionController())
                for i, color in enumerate([(240,)*3, (87, 42, 40), (94, 39, 37), (240,)*3]):
                    target = fish if i in (1, 2) else left+137
                    with self.subTest(rod=rod, left=left, color=color):
                        d = reader(self.frame(left, fish=target, color=color), i*.01)
                        self.assertIsNotNone(d)
                        self.assertAlmostEqual(d["bar_c"], left+136.5, delta=2)
                        self.assertAlmostEqual(d["fish_x"], target, delta=2)

    def test_wishkeeper_degrade_antes_do_alerta(self):
        fisch.CFG["presets"] = {"custom:A": dict(shapes=True, rgb=[240]*3, end=None, tol=5)}
        for rod in ("general", "normal", "merlin", "custom:A"):
            fisch.CFG["rod"] = rod
            read = fisch.reel_reader(fisch.PrecisionController())
            for i, fish in enumerate((378, 540, 690, 220, 115, 378)):
                img = self.frame(width=0, fish=None)
                img[39:67, 44:100] = (87, 42, 40)
                img[32:74, 200:556] = np.linspace((240, 63, 80), (155, 18, 49), 42)[:, None]
                img[25:54, 362:393] = 230
                img[26:80, fish-4:fish+4] = (67, 75, 91)
                with self.subTest(rod=rod, fish=fish):
                    d = read(img, .012*i)
                    self.assertAlmostEqual(d["bar_c"], 377.5, delta=2)
                    self.assertAlmostEqual(d["fish_x"], fish-.5, delta=1)
                    self.assertFalse(d.get("alert"))
                    self.assertTrue(fisch.detect(img[:, :, ::-1]).get("wishkeeper"))

    def test_wishmas_em_cenario_alaranjado(self):
        # O reflexo cobre quase toda a largura. A decoração no meio da
        # barra não deve substituir as pontas quando o peixe atravessa.
        for bg in ((212, 74, 60), (165, 35, 24), (230, 93, 81)):
            read = fisch.reel_reader(fisch.PrecisionController())
            for i, fish in enumerate((314, 205, 525, 100, 337)):
                left = 46 + 2*i
                img = np.full((106, 796, 3), bg, np.uint8)
                img[56:84, 47:731] = (53, 20, 20)
                img[50:91, left:left+343] = np.linspace(
                    (239, 63, 80), (153, 17, 49), 41)[:, None]
                img[31:74, left+150:left+190] = 230
                img[43:96, fish-4:fish+4] = (67, 75, 91)
                with self.subTest(bg=bg, fish=fish):
                    d = read(img, i/90)
                    self.assertTrue(d.get("wishkeeper"))
                    self.assertAlmostEqual(d["bar_c"], left+171, delta=2)
                    self.assertAlmostEqual(d["fish_x"], fish-.5, delta=1)
                    self.assertAlmostEqual(d["bar_r"]-d["bar_l"]+1, 343, delta=4)

    def test_wishkeeper_nao_confunde_fundo_ou_vermelho_uniforme(self):
        img = self.frame(width=0, fish=None)
        img[32:74, 200:556] = (205, 31, 41)
        self.assertIsNone(fisch.wishkeeper_bar(img[26:80], 378, 12))
        img[32:74, 200:556] = np.linspace((240, 63, 80), (155, 18, 49), 42)[:, None]
        self.assertIsNone(fisch.detect_merlin(img))
        img[26:80, 374:382] = (67, 75, 91)
        self.assertIsNone(fisch.detect_preset(img, dict(rgb=[240]*3, end=None, tol=5)))

    def test_alerta_estreito_e_canais_invertidos(self):
        for width in (26, 48, 274):
            img = self.frame(width=width)
            for frame in [img, img[:, :, ::-1]]:
                d = fisch.detect(frame, tracking=True)
                self.assertIsNotNone(d)
                self.assertEqual((d["bar_l"], d["bar_r"]), (44, 43+width))

    def test_fundo_vermelho_e_perfil_estrito(self):
        for img in [self.frame(fish=None), self.frame(width=0)]:
            d = fisch.detect(img)
            self.assertTrue(d is None or d["fish_x"] is None)
        img = self.frame(width=0)
        img[:, 44:318] = (87, 42, 40)
        self.assertIsNone(fisch.detect(img))
        p = dict(rgb=[240]*3, end=None, tol=5)
        self.assertIsNone(fisch.detect_preset(self.frame(), p))

    def test_bordas_de_baixo_contraste_e_reflexo_branco(self):
        img = self.frame()
        img[25:39, 44:318] = (108, 61, 59)
        img[67:81, 44:318] = (108, 61, 59)
        for tracking in (False, True):
            d = fisch.detect(img, tracking=tracking)
            self.assertAlmostEqual(d["bar_c"], 180.5, delta=1)
            self.assertAlmostEqual(d["fish_x"], 587, delta=1)

    def test_barra_branca_sobre_peixe_tem_prioridade(self):
        img = self.frame()
        img[35:71, 470:680] = 240
        img[26:80, 584:591] = (67, 75, 91)
        self.assertAlmostEqual(fisch.detect(img, tracking=True)["bar_c"], 574.5, delta=2)

    def test_ponta_encoberta_apos_alerta(self):
        tracker = fisch.skins.Tracker(shapes=False)
        img = self.frame()
        tracker.read(img, 0., fisch.detect)
        partial = dict(bar_l=44, bar_r=307, bar_c=175.5, fish_x=312)
        d = tracker.read(img, .01, lambda _: partial)
        self.assertEqual((d["bar_c"], d["source"]), (180.5, "partial"))
        shrink = dict(bar_l=49, bar_r=312, bar_c=180.5, fish_x=312)
        d = tracker.read(img, .02, lambda _: shrink)
        self.assertEqual((d["bar_l"], d["bar_r"]), (49, 312))
