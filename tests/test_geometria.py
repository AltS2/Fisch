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
        screen.grab_region.side_effect = frames[1:] + [np.zeros((135, 1171, 3), np.uint8)]
        first = fisch.detect(frames[0])
        self.assertTrue(fisch.confirm_reel(screen, Event(), first, tracking=True))
        self.assertFalse(fisch.confirm_reel(screen, Event(), None))

    def test_cenario_gerado(self):
        result = visual.run(seed=304, reels=3, frames=50)
        self.assertLessEqual(result["wrong"]+result["lost"], 5)

    def test_rgb_continuo_com_ruido_e_pontas_encobertas(self):
        for rod in ("general", "merlin", "normal", "custom:A"):
            for kind in range(4):
                fisch.CFG["rod"] = rod
                read = fisch.reel_reader(fisch.PrecisionController())
                rng = np.random.default_rng(51)
                for i in range(48):
                    img, x, width, fish = visual.rgb_scene(i, kind, rng)
                    with self.subTest(rod=rod, kind=kind, frame=i):
                        d = read(img, i/90)
                        self.assertIsNotNone(d)
                        self.assertAlmostEqual(d["bar_c"], x, delta=3)
                        self.assertAlmostEqual(d["fish_x"], fish, delta=1)
                        self.assertAlmostEqual(d["bar_r"]-d["bar_l"]+1, width, delta=6)

    def test_degrade_sem_trilho_com_pontas_de_cores_independentes(self):
        read = fisch.reel_reader(fisch.PrecisionController())
        for i in range(180):
            x = 400+round(50*np.sin(.03*i))
            width = 2*round(80+55*np.sin(.21*i))
            fish = x+round(130*np.sin(.15*i))
            img = np.full((96, 806, 3), 104, np.uint8)
            phase = np.arange(width)[:, None]*4.5/width+np.arange(3)*2.094+.25*i
            img[24:64, x-width//2:x+width//2] = 128+90*np.sin(phase) if i else 240
            img[12:76, fish-4:fish+4] = fisch.CFG["fish_rgb"]
            with self.subTest(frame=i):
                d = read(img, i/90)
                self.assertIsNotNone(d)
                self.assertAlmostEqual(d["bar_c"], x-.5, delta=4)
                self.assertAlmostEqual(d["fish_x"], fish-.5, delta=1)
                self.assertAlmostEqual(d["bar_r"]-d["bar_l"]+1, width, delta=9)

    def test_trilho_duplo_sem_controle_nao_e_barra(self):
        img = self.frame(fish=403)
        img[37:69, 15:791] = 92
        img[27:79, 399:407] = self.palette[3]
        self.assertIsNone(fisch.skins._strip_geometry(img, 402.5))

class Efeitos(unittest.TestCase):
    def setUp(self):
        presets = {"custom:A": dict(rgb=[240]*3, tol=3, end=None, shapes=True)}
        self.enterContext(patch.object(fisch, "CFG", dict(fisch.DEFAULTS, rod="general", presets=presets)))

    def test_ruinous_muda_cor_encolhe_e_sofre_corte(self):
        for rod in ("general", "normal", "merlin", "custom:A"):
            fisch.CFG["rod"] = rod
            read = fisch.reel_reader(fisch.PrecisionController())
            for i, color in enumerate(((241,)*3, (239, 103, 99), (252, 0, 0), (74, 58, 45))):
                img = np.zeros((106, 806, 3), np.uint8)
                img[[28, 60], 14:792] = 60
                x, half, fish = 400-5*i, 147-28*i, 405-35*i
                img[24:64, x-half:x+half] = color
                img[11:76, fish-5:fish+5] = (66, 74, 90)
                img[39:49, 220:515] = 0
                d = read(img, .06*i)
                self.assertEqual(d["style"], "ruinous")
                self.assertAlmostEqual(d["bar_c"], x-.5, delta=1)
                self.assertAlmostEqual(d["fish_x"], fish-.5, delta=1)
                self.assertEqual(d["bar_r"]-d["bar_l"]+1, 2*half)
            img[:, fish-5:fish+5] = 0
            self.assertIsNone(fisch.skins.styled(img))

    def test_pastel_com_marcador_em_degrade(self):
        img = np.zeros((106, 806, 3), np.uint8)
        img[28:60, 14:792] = (170, 161, 205)
        img[22:66, 270:508] = (186, 212, 251)
        img[12:76, 570:578] = np.linspace((80, 238, 250), (202, 145, 248), 64)[:, None]
        d = fisch.detect(img)
        self.assertEqual((d["bar_l"], d["bar_r"], d["fish_x"]), (270, 507, 573.5))
        fisch.CFG["rod"] = "custom:A"
        fisch.CFG["presets"]["custom:A"]["shapes"] = False
        self.assertIsNone(fisch.detect(img))

    def test_colher_com_cabo_fino_e_inscricao(self):
        img = np.zeros((106, 806, 3), np.uint8)
        img[28:60, 14:792] = (92, 50, 130)
        img[12:76, 200:320] = 230
        img[29:59, 320:650] = 40
        img[36:52, 320:650] = 235
        img[36:52, 530:550] = 60
        img[12:76, 400:408] = (198, 220, 246)
        d = fisch.detect(img)
        self.assertEqual(d["style"], "spoon")
        self.assertAlmostEqual(d["bar_c"], 430, delta=2)
        self.assertEqual(d["fish_x"], 403.5)
        img[:, 400:408] = 0
        self.assertIsNone(fisch.skins.styled(img))

    def test_boss_degrade_recorte_deslocado_e_cortes(self):
        for rod in ("general", "merlin", "normal", "custom:A"):
            fisch.CFG["rod"] = rod
            read = fisch.reel_reader(fisch.PrecisionController())
            for i in range(120):
                image, center, width, fish = visual.boss_scene(i, 573, offset=-17)
                with self.subTest(rod=rod, frame=i):
                    d = read(image, i/90)
                    self.assertIsNotNone(d)
                    self.assertAlmostEqual(d["bar_c"], center, delta=4)
                    self.assertAlmostEqual(d["fish_x"], fish, delta=1)
                    self.assertAlmostEqual(d["bar_r"]-d["bar_l"]+1, width, delta=8)

    def test_boss_sem_marcador_ou_sem_barra(self):
        for i in (0, 32, 93):
            img, *_ = visual.boss_scene(i, marker=False)
            self.assertIsNone(fisch.skins.styled(img))
        img, x, width, fish = visual.boss_scene(0)
        img[:, :] = (30, 16, 39)
        img[26:50, 10:-10] = (161, 166, 197)
        img[16:60, 283:289] = np.linspace((65, 244, 255), (206, 134, 251), 44)[:, None]
        self.assertIsNone(fisch.skins.styled(img))

    def test_empurrao_confirmado_sem_esperar_memoria_expirar(self):
        p = dict(rgb=[208, 50, 142], end=None, tol=0, fish_rgb=[48, 185, 244], fish_tol=3)
        fisch.CFG.update(rod="custom:B", presets={"custom:B": p})
        read = fisch.reel_reader(fisch.Controller())
        def scene(x):
            img = np.zeros((90, 806, 3), np.uint8)
            img[24:64, x-55:x+55] = p["rgb"]
            img[9:79, 435:443] = p["fish_rgb"]
            return img
        self.assertIsNotNone(read(scene(330), 0))
        self.assertIsNone(read(scene(410), .01))
        self.assertIsNone(read(scene(520), .02))
        self.assertAlmostEqual(read(scene(521), .03)["bar_c"], 520.5)
        self.assertIsNone(read(np.zeros_like(scene(521)), .04))

    def test_pastel_com_fundo_quase_igual_ao_trilho(self):
        image, center, width, fish = visual.boss_scene(0, effect=False)
        image[np.all(image == (30, 16, 39), axis=2)] = (160, 156, 191)
        d = fisch.skins.styled(image)
        self.assertAlmostEqual(d["fish_x"], fish, delta=1)
        self.assertAlmostEqual(d["bar_c"], center, delta=1)
        self.assertEqual(d["bar_r"]-d["bar_l"]+1, width)


class ContornosDinamicos(unittest.TestCase):
    def test_cores_tamanho_inclinacao_e_recorte(self):
        for mode in ("general", "merlin", "normal", "custom:A"):
            cases = visual.run_extreme(seed=45, frames=65, rod=mode)
            for name, row in cases.items():
                with self.subTest(mode=mode, effect=name):
                    self.assertLessEqual(row["lost"], 1)
                    self.assertEqual(row["wrong"], 0)
                    self.assertLessEqual(max(row["p95_px"][:2]), 2)

    def test_simbolo_sozinho_exige_linha_recente(self):
        rng = np.random.default_rng(35)
        tr = fisch.skins.Silhouette()
        a, *_ = visual.extreme_scene(7, rng, 2)
        b, _, _, fish = visual.extreme_scene(8, rng, 2)
        self.assertIsNone(tr.read(b, 0))
        tr.learn(tr.read(a, .01), .01)
        recovered = tr.read(b, .03)
        self.assertTrue(recovered["icon_only"])
        self.assertAlmostEqual(recovered["fish_x"], fish, delta=1)
        self.assertIsNone(tr.read(b, .16))

    def test_trilho_sem_peixe_e_sem_barra(self):
        tr = fisch.skins.Silhouette()
        a = np.full((106,806,3), 44, np.uint8)
        a[37:69,14:792] = 122
        a[20:86,380:400] = 216
        self.assertIsNone(tr.read(a, 0))
        a[20:86,380:400] = a[20:86,330:350]
        a[33:73,255:565] = (18, 235, 111)
        self.assertIsNone(tr.read(a, .01))
        # Não aceite ornamentos alinhados em um fundo muito decorado.
        for x in range(80,720,120):
            a[15:36,x:x+6] = a[70:91,x:x+6] = 244
        self.assertIsNone(tr.read(a, .02))

    def test_movimento_independente_e_validade(self):
        tr = fisch.skins.Silhouette()
        for i in range(6):
            tr.learn(dict(bar_l=200+i*3, bar_r=500-i, fish_x=410-i*8), i*.012)
        self.assertGreater(tr.left.predict(.072), 215)
        self.assertLess(tr.right.predict(.072), 495)
        self.assertLess(tr.fish.predict(.072), 370)
        self.assertIsNone(tr.fish.predict(.4))


class EfeitosConcorrentes(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(fisch, "CFG", dict(fisch.DEFAULTS, rod="general")))

    def test_cortes_cor_antiga_e_riscos_nos_dois_sentidos(self):
        for name, result in visual.run_interference(frames=42).items():
            with self.subTest(effect=name):
                self.assertEqual(result["lost"], 0)
                self.assertEqual(result["wrong_fish"], 0)
                self.assertEqual(result["wrong_bar"], 0)

    def test_efeito_cruza_o_marcador_e_se_afasta(self):
        for side in (-1,1):
            read = fisch.reel_reader(fisch.PrecisionController())
            for i in range(38):
                img,x,fish = visual.interference_scene(i, "duplicate", side)
                if i < 6 or 22 <= i <= 34:
                    old = 403-side*189
                    new = round(x+side*68)
                    img[:,new-5:new+5] = img[:,old-5:old+5]
                    img[:,old-5:old+5] = img[:,old+8:old+18]
                d = read(img,i/90)
                self.assertIsNotNone(d)
                self.assertAlmostEqual(d["fish_x"], fish, delta=5)

    def test_pastel_com_segundo_degrade_e_saltos(self):
        read = fisch.reel_reader(fisch.PrecisionController())
        line = np.linspace((65,244,255),(206,134,251),44)[:,None]
        for i in range(240):
            img,x,_,fish = visual.boss_scene(max(0,i-10))
            if i < 5 or 11 <= i%50 <= 24:
                img[16:60,83:89] = line
            d = read(img,i/90)
            self.assertIsNotNone(d)
            self.assertAlmostEqual(d["fish_x"],fish,delta=2)
            self.assertAlmostEqual(d["bar_c"],x,delta=5)
