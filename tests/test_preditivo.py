"""Controle offline, sem relógio real, captura ou injeção de eventos."""

import json
import unittest
from unittest.mock import patch

import fisica
import fisch as f


def presets():
    return {
        "custom:" + name: dict(
            rgb=[240] * 3,
            tol=10,
            end=None,
            shapes=name == "A",
            own_physics=name == "B",
            physics=MODEL.copy(),
        )
        for name in "AB"
    }


MODEL = dict(
    left=620.0,
    right=660.0,
    drag=0.0,
    delay=0.055,
    screen=1920,
    score=0.8,
    peak_left=180.0,
    peak_right=180.0,
)


class Preditivo(unittest.TestCase):
    def test_atraso_e_forca_temporarios(self):
        original = MODEL.copy()
        c = fisica.Predictive(original, 1920)
        x, v = 400.0, 0.0
        for i in range(800):
            if i % 20 == 0:
                c.command(i * 0.01, (i // 20) % 2 == 0)
            c.learn(i * 0.01, x, 80)
            if i >= 8:
                a = 850 if ((i - 8) // 20) % 2 == 0 else -850
                x += v * 0.01 + 0.00005 * a
                v += 0.01 * a
        self.assertAlmostEqual(c.live["delay"], 0.08, delta=0.012)
        for key in ("left", "right"):
            self.assertGreater(c.live[key], 730)
            self.assertLessEqual(c.live[key], 1.45 * original[key])
        self.assertEqual(original, MODEL)
        self.assertEqual(fisica.Predictive(original, 1920).live, MODEL)

    def test_ignora_quadro_atrasado_e_reinicia_apos_lacuna(self):
        c = fisica.Predictive(MODEL, 1920)
        c.step(400, 450, 100, 1.0)
        c.step(401, 470, 100, 1.02, 0.004)
        self.assertAlmostEqual(c.previous, 1.016)
        self.assertGreater(c.fish.v, 0)
        c.step(100, 100, 90, 1.03, 0.03)
        self.assertAlmostEqual(c.previous, 1.016)
        c.step(210, 230, 38, 1.2)
        self.assertEqual((c.bar.x, c.fish.x, c.bar.v, c.fish.v), (210, 230, 0, 0))
        json.dumps(c.decision(0.2, 230), allow_nan=False)

    def test_comandos_pendentes_eixo_invertido_e_escala(self):
        c = fisica.Predictive(MODEL, 960, False)
        c.command(0.0, True)
        c.command(0.02, False)
        dx, v = c.propagate(0.055, 0.095, 0.0, 0.055)
        self.assertAlmostEqual(v, 0.4)
        self.assertLess(dx, 0)
        self.assertEqual(c.live["right"], 330.0)

    def test_nao_aprende_com_borda_inferida(self):
        c = fisica.Predictive(MODEL, 1920)
        for i in range(60):
            c.step(300 + i, 320, 50, i * 0.01, partial=True)
        self.assertFalse(c.history)
        self.assertEqual(c.live, MODEL)

    def test_mpc_e_estabilizacao(self):
        c = fisica.Predictive(MODEL, 1920)
        c.step(250, 250, 35, 0.0)
        self.assertEqual(c.reason, "settle")
        c.step(250, 260, 35, 0.016)
        self.assertEqual(c.reason, "mpc")
        self.assertTrue(c.hold)
        for i in range(1, 10):
            c.step(250, 260 - i * 5, 35, 0.016 + i * 0.01)
        self.assertFalse(c.hold)

    def test_integracao_com_perfil_e_fallback(self):
        import test_recuperacao as r
        from copy import deepcopy
        from tempfile import TemporaryDirectory
        from pathlib import Path

        with TemporaryDirectory() as folder:
            for rod, enabled, valid, precise in [
                *[
                    (name, True, True, True)
                    for name in ("merlin", "general", "custom:A", "custom:B")
                ],
                ("normal", True, True, True),
                ("normal", False, True, True),
                ("normal", True, False, True),
                ("normal", True, True, False),
            ]:
                g = r.Jogo()
                cfg = dict(
                    deepcopy(f.DEFAULTS),
                    rod=rod,
                    presets=presets(),
                    predictive=enabled,
                    physics=MODEL.copy() if valid else {},
                    precision=precise,
                    loop_sleep=0.01,
                    reel_end_grace=0.15,
                    use_physics=True,
                )
                g.grab_region = lambda area: g.fish if g.t < 0.4 else g.empty
                with (
                    patch.multiple(
                        f,
                        time=g,
                        CFG=cfg,
                        report=lambda *a: None,
                        SETTINGS=Path(folder) / "settings.json",
                    ),
                    patch.object(f, "save_reel") as save,
                ):
                    self.assertTrue(f.reel(g, g, g))
                    controller = save.call_args.args[0]
                    self.assertEqual(
                        isinstance(controller, fisica.Predictive), enabled and valid and precise
                    )
                    self.assertFalse(g.down)
                    if enabled and valid and precise:
                        rows = list(save.call_args.args[3])
                        self.assertTrue(any("frame_age" in row for row in rows))
                        self.assertTrue(any(row["reason"] == "lost" for row in rows))

    def test_marcador_salta_e_deixa_faixa_semelhante(self):
        import numpy as np

        for rod in ("merlin", "general", "normal", "custom:A", "custom:B"):
            for color in ((75, 75, 83), (37, 110, 86)):
                with (
                    self.subTest(rod=rod, color=color),
                    patch.object(f, "CFG", dict(f.DEFAULTS, rod=rod, presets=presets())),
                ):
                    c = fisica.Predictive(MODEL, 1920)
                    read = f.reel_reader(c)
                    for i in range(18):
                        a = np.full((106, 806, 3), 26, np.uint8)
                        a[28:60, 15:790] = (51, 45, 69)
                        half = 90 if i < 15 else 18
                        a[24:64, 400 - half : 400 + half] = 240
                        fish = 415 if i < 12 else 535
                        if i >= 12:
                            a[12:76, 411:419] = color
                        a[12:76, fish - 4 : fish + 4] = f.CFG["fish_rgb"]
                        d = read(a, i / 90)
                        self.assertAlmostEqual(d["fish_x"], fish, delta=2)
                        self.assertAlmostEqual(d["bar_c"], 399.5, delta=4)
                        c.step(d["bar_c"], d["fish_x"], 2 * half, i / 90)

    def test_ziguezague_temporario(self):
        c = fisica.Predictive(MODEL, 1920)
        for i in range(25):
            c.step(300, 300 + 4 * abs(10 - i % 20), 50, i / 100)
        self.assertGreater(c.zigzag_until, 0.24)
        c.step(300, 300, 50, 0.35)
        self.assertLess(c.zigzag_until, 0.35)

    def test_virada_de_dois_pixels_e_ruido_de_um(self):
        for sign in (-1, 1):
            c = fisica.Predictive(MODEL, 1920)
            for i in range(5):
                c.step(300, 300 + sign * 3 * i, 50, i * 0.01)
            c.step(300, 300 + sign * 10, 50, 0.05)
            self.assertEqual(c.reason, "turn")
            self.assertEqual(c.hold, sign < 0)
            c.step(300, 300 + sign * 11, 50, 0.06)
            self.assertNotEqual(c.reason, "turn")

    def test_apenas_comandos_enviados_entram_na_previsao(self):
        c = fisica.Predictive(MODEL, 1920, external_clock=True)
        right = c.step(300, 410, 50, 0.015, 0.01)
        self.assertTrue(right)
        self.assertFalse(c.commands)
        c.command(0.017, right)
        self.assertEqual(list(c.commands), [(0.017, True)])
        c.choose(0.03, 50)
        self.assertAlmostEqual(c.age, 0.025)
        self.assertEqual(len(c.commands), 1)

    def test_menu_controle(self):
        import hud
        from copy import deepcopy
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from contextlib import nullcontext

        app = hud.W.QApplication.instance() or hud.W.QApplication([])
        with (
            TemporaryDirectory() as folder,
            patch.multiple(
                f, CFG=deepcopy(f.DEFAULTS), report=None, SETTINGS=Path(folder) / "settings.json"
            ),
            (
                patch.object(hud.evdev, "list_devices", return_value=[])
                if hasattr(hud, "evdev")
                else nullcontext()
            ),
        ):
            window = hud.Window(f)
            window.timer.stop()
            dialog = hud.Settings(window)
            fields = dialog.fields
            fields["precision"].setChecked(True)
            fields["use_physics"].setChecked(True)
            self.assertTrue(fields["predictive"].isEnabled())
            fields["predictive"].setChecked(False)
            fields["use_physics"].setChecked(False)
            self.assertFalse(fields["predictive"].isEnabled())
            if "frame_mode" in fields:
                fields["frame_mode"].setCurrentIndex(fields["frame_mode"].findData("sync"))
            dialog.save()
            saved = json.loads(f.SETTINGS.read_text(encoding="utf-8"))
            self.assertFalse(saved["predictive"])
            if "frame_mode" in fields:
                self.assertEqual(saved["frame_mode"], "sync")
            window.close()

    def test_simulador_sem_calibracoes_ou_captura(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import simulador

        with (
            TemporaryDirectory() as folder,
            patch.object(f, "Input", side_effect=AssertionError),
            patch.object(f, "Screen", side_effect=AssertionError),
        ):
            cases = simulador.scenarios(Path(folder), MODEL)
            self.assertGreater(len(cases), 10)
            for profile in simulador.PROFILES[:2]:
                result = simulador.simulate(*cases[1], MODEL, profile)
                self.assertGreaterEqual(result["error_px"], 0)
                self.assertLessEqual(result["outside_pct"], 100)
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_reproducao_de_auditoria_nao_altera_original(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import simulador

        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "auditoria").mkdir()
            record = root / "auditoria" / "reel-00.json"
            data = dict(
                status="ended",
                screen=1920,
                decisions=[
                    dict(t=i * 0.012, fish=300 + i, raw_width=100 - i, raw_center=300)
                    for i in range(50)
                ],
            )
            original = json.dumps(data)
            record.write_text(original)
            result = simulador.replay(root, MODEL)
            self.assertEqual(result["reels"], 1)
            self.assertEqual(set(result["metrics"]), {"preditivo", "anterior"})
            self.assertEqual(record.read_text(), original)

    def test_empurrao_nao_vira_velocidade_ficticia(self):
        for sign in (-1, 1):
            c = fisica.Predictive(MODEL, 1920)
            for i in range(20):
                c.step(400, 400, 160, i/90)
            down = c.step(400+sign*70, 400, 68, 20/90)
            self.assertEqual(c.bar.x, 400+sign*70)
            self.assertEqual(c.bar.v, 0)
            self.assertEqual(down, sign < 0)
            self.assertEqual(len(c.history), 1)

    def test_lentidao_temporaria_nao_substitui_calibracao(self):
        model = MODEL.copy()
        c = fisica.Predictive(model, 1920)
        c.command(0., True)
        for i in range(44):
            t = i/100
            c.learn(t, 300+90*t*t, 80)
        self.assertLess(c.mobility, .6)
        for i in range(44, 200):
            c.step(315, 315, 80, i/100, partial=True)
        self.assertGreater(c.mobility, .94)
        self.assertEqual(MODEL, model)
        self.assertEqual(fisica.Predictive(model, 1920).mobility, 1.)

    def test_forca_efetiva_reage_a_lentidao_extrema(self):
        for right in (False, True):
            model = MODEL.copy()
            c = fisica.Predictive(model, 1920)
            c.command(0., right)
            sign = 1 if right else -1
            for i in range(80):
                t = i/100
                c.learn(t, 300+sign*round(16*t*t), 90)
            self.assertLess(c.mobility, .25)
            self.assertGreaterEqual(c.mobility, .05)
            _, velocity = c.propagate(.75, .80, 0., c.live["delay"])
            self.assertGreater(sign*velocity, 0.)
            self.assertLess(abs(velocity), 10.)
            self.assertEqual(model, MODEL)

    def test_virada_nao_confunde_aceleracao_com_empurrao(self):
        c = fisica.Predictive(MODEL, 1920)
        for i in range(12):
            c.step(300, 310+i*3, 90, i*.01)
        c.step(370, 342, 38, .12)
        self.assertEqual(c.weak_votes, 0)
        self.assertTrue(c.decision(.12, 342)["pushed"])
        self.assertFalse(c.hold)
        self.assertEqual(c.bar.v, 0.)
        self.assertEqual(c.live, MODEL)

    def test_simulador_extremo_varia_fps_e_forca(self):
        import simulador

        with patch.object(f, "Input", side_effect=AssertionError), patch.object(
            f, "Screen", side_effect=AssertionError
        ):
            result = simulador.extreme(MODEL)
        self.assertEqual(result["cases"], 108)
        self.assertEqual(len(result["groups"]), 9)
        self.assertIn("24fps/0.05", result["groups"])
        self.assertIn("120fps/1", result["groups"])
        self.assertLess(result["outside_pct"], 55)
