"""Simula o jogo sem abrir dispositivos, alterar ajustes ou esperar em tempo real."""
from copy import deepcopy
from pathlib import Path
import tempfile
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
import fisch as f


class Jogo:
    w, h = 1920, 1080
    e = SimpleNamespace(KEY_ENTER=28)

    def __init__(self):
        self.t = 0.
        self.down = self.stopped = self.closed = False
        self.events = []
        self.keys = []
        self.empty = np.zeros((80, 400, 3), np.uint8)
        self.light = self.empty.copy()
        self.light[20:60, 100:280] = 240
        self.fish = self.light.copy()
        self.fish[8:72, 210:218] = [67, 75, 91]
        self.image = self.empty

    def monotonic(self):
        return self.t

    def is_set(self):
        return self.stopped

    def wait(self, delay):
        self.t += delay
        if self.t > 90:
            raise AssertionError("sessão sem progresso")
        return self.stopped

    def grab_region(self, region):
        return self.image

    def hold(self, down):
        if self.down != down:
            self.events.append((self.t, down))
        self.down = down

    def tap(self, key, delay=.02):
        self.keys.append((self.t, key))
        self.wait(delay)

    def close(self):
        self.closed = True
        self.hold(False)


class Recuperacao(unittest.TestCase):
    def setUp(self):
        self.game = g = Jogo()
        self.messages = []
        self.enterContext(patch.multiple(
            f, SETTINGS=Path(self.enterContext(tempfile.TemporaryDirectory()))/"cfg.json",
            time=g, Input=lambda: g, Screen=lambda: g,
            report=lambda k, v: self.messages.append((k, v)),
            CFG=dict(deepcopy(f.DEFAULTS), precision=True, rod="general",
                     reel_timeout=600, loop_sleep=.04, shake_start_delay=.1,
                     reel_end_grace=.3, max_fails=2, infinite=False)))

    def test_infinito_recupera_inicializacao_e_mil_ciclos(self):
        g = self.game
        f.CFG.update(infinite=True, max_fails=2, after_catch_wait=0.)
        tries = 0

        def screen():
            nonlocal tries
            tries += 1
            if tries <= 4:
                raise f.CaptureError("indisponível")
            return g

        attempts = 0

        def cast(*args):
            nonlocal attempts
            attempts += 1
            if 201 <= attempts <= 212:
                raise OSError("entrada")
            if attempts > 1012:
                g.stopped = True
                return False
            return True

        with patch.multiple(f, Screen=screen, cast=cast, shake=lambda *a, **kw: True,
                            reel=lambda *a: True):
            f.session(g, g)
        self.assertEqual(self.messages.count(("cycle", 1)), 1000)
        self.assertTrue(g.closed and g.stopped and not g.down)
        self.assertLess(g.t, 12.)

    def test_infinito_relanca_rapido_apos_tempo_fixo_ignorado(self):
        g = self.game
        f.CFG.update(infinite=True, cast_mode="time", cast_hold=.2,
                     shake_timeout=30, after_catch_wait=0., nav_key_once=False)
        starts = []

        def cast(*args):
            starts.append(g.t)
            if len(starts) == 4:
                g.stopped = True
                return False
            g.wait(.2)
            return True

        def frame(area):
            age = g.t - starts[-1]
            if len(starts) in (1, 3) and .8 < age < 1.4:
                return g.fish
            return g.empty

        g.grab_region = frame
        with patch.object(f, "cast", cast):
            f.session(g, g)
        self.assertEqual(self.messages.count(("cycle", 1)), 2)
        self.assertLess(starts[1], 1.8)
        self.assertLess(starts[2]-starts[1], 3.2)
        self.assertFalse(g.down)

    def test_infinito_imagem_congelada_nao_retoma_em_loop(self):
        g = self.game
        g.image = g.fish
        f.CFG.update(infinite=True, max_fails=1)
        with patch.object(f, "cast", side_effect=[True, False]) as cast:
            f.session(g, g)
        self.assertEqual(cast.call_count, 2)
        self.assertLess(g.t, 5.)
        self.assertNotIn(("cycle", 1), self.messages)

    def test_reel_direto_apos_lancar_nao_envia_teclas(self):
        g = self.game
        f.CFG.update(nav_key_once=True, infinite=False, cycle_limit=1, cast_mode="time")
        g.image = g.fish
        with patch.object(f, "reel", return_value=True) as reel:
            f.session(g, g)
        self.assertEqual([down for _, down in g.events], [True, False])
        self.assertEqual(g.keys, [])
        reel.assert_called_once()

    def test_tecla_de_navegacao_e_shake_rapido(self):
        g = self.game
        nav = 25
        f.CFG.update(key_navigation="KEY_P", shake_start_delay=.02, shake_timeout=.5)
        enter = g.e.KEY_ENTER
        for enabled, after, expected in [(True, 0, []), (True, 1, [nav, nav]),
                                         (True, 2, [nav, enter, nav]),
                                         (False, 1, [enter]), (True, 3, [nav, enter, enter, nav])]:
            with self.subTest(enabled=enabled, after=after):
                g.keys.clear()
                f.CFG["nav_key_once"] = enabled
                g.grab_region = lambda _: g.fish if len(g.keys) >= after else g.empty
                self.assertTrue(f.shake(g, g, g))
                self.assertEqual([k for _, k in g.keys], expected)

    def test_navegacao_por_shake_com_saida_em_falhas(self):
        g = self.game
        f.CFG.update(nav_key_once=True, shake_timeout=.6)
        nav = 43
        for case in ("reel", "reel", "timeout", "capture", "stop", "instant"):
            g.keys.clear()
            def frame(area):
                if case == "instant":
                    return g.fish
                if len(g.keys) >= 3:
                    if case == "reel":
                        return g.fish
                    if case == "capture":
                        raise OSError("GDI")
                    if case == "stop":
                        g.stopped = True
                return g.empty
            g.grab_region = frame
            g.stopped = False
            if case == "capture":
                with self.assertRaises(OSError):
                    f.shake(g, g, g)
            else:
                self.assertEqual(f.shake(g, g, g), case in ("reel", "instant"))
            keys = [k for _, k in g.keys]
            if case == "instant":
                self.assertEqual(keys, [])
            else:
                self.assertEqual(keys[0], nav)
                self.assertEqual(keys[-1], nav)
                self.assertGreaterEqual(len(keys), 4)
                self.assertEqual(set(keys[1:-1]), {g.e.KEY_ENTER})

    def test_auditoria_do_reel(self):
        g = self.game
        g.grab_region = lambda area: g.fish if g.t < .35 else g.empty
        self.assertTrue(f.reel(g, g, g))
        path, = (f.SETTINGS.parent/"auditoria").glob("*.json")
        record = json.loads(path.read_text())
        self.assertEqual(record["inputs"], [list(ev) for ev in g.events])
        self.assertIn("predicted_error", record["decisions"][0])
        self.assertIn("bar_v", record["decisions"][0])
        self.assertIn("fish_v", record["decisions"][0])
        self.assertIn("lost", {row["reason"] for row in record["decisions"]})
        self.assertFalse(g.down)

    def test_falha_de_gravacao_nao_interrompe_reel(self):
        g = self.game
        g.grab_region = lambda area: g.fish if g.t < .2 else g.empty
        with patch.object(f.fisica, "write_record", side_effect=OSError("sem espaço")):
            self.assertTrue(f.reel(g, g, g))
        self.assertFalse(g.down)

    def test_auditoria_preserva_arquivos_alheios(self):
        directory = f.SETTINGS.parent / "auditoria"
        directory.mkdir()
        other = directory / "outro.json"
        other.touch()
        for i in range(22):
            f.save_reel(f.Controller(), 0, [], [], str(i))
        self.assertTrue(other.exists())
        files = sorted(directory.glob("reel-*.json"))
        self.assertEqual(len(files), 20)
        self.assertEqual(json.loads(files[0].read_text())["status"], "2")

    def test_barra_que_encolhe_durante_reel_em_todos_os_modos(self):
        f.CFG.update(loop_sleep=.01, presets={"custom:A": dict(rgb=[240]*3, end=None, tol=5)})
        for rod in ("normal", "merlin", "general", "custom:A"):
            for precise in (False, True):
                with self.subTest(rod=rod, precise=precise):
                    f.CFG.update(rod=rod, precision=precise)
                    g = Jogo()
                    small = np.zeros((80, 806, 3), np.uint8)
                    small[20:60, 191:209] = 240
                    if rod == "normal":
                        self.assertIsNone(f.detect(small, tracking=True))
                    small[8:72, 196:204] = f.CFG["fish_rgb"]
                    if rod == "normal":
                        self.assertIsNone(f.detect(small))

                    def frame(area):
                        if g.t < .1:
                            return g.fish
                        return small if g.t < 1 else g.empty

                    g.grab_region = frame
                    with patch.object(f, "time", g):
                        self.assertTrue(f.reel(g, g, g))
                    latest = max((f.SETTINGS.parent/"auditoria").glob("reel-*.json"))
                    saved = json.loads(latest.read_text())
                    self.assertEqual((saved["rod"], saved["precision"]), (rod, precise))
                    self.assertGreater(g.t, 1.)
                    self.assertGreater(sum(.3 < t < 1 and down for t, down in g.events), 5)
                    self.assertFalse(g.down)

    def test_perda_do_marcador_nao_prolonga_pulso(self):
        for precise in (False, True):
            with self.subTest(precise=precise):
                f.CFG.update(rod="normal", precision=precise, loop_sleep=.01)
                g = Jogo()
                centered = g.light.copy()
                centered[8:72, 186:194] = f.CFG["fish_rgb"]
                # O marcador desaparece durante o primeiro clique.
                g.grab_region = lambda area: g.light if g.events else centered
                with patch.object(f, "time", g):
                    self.assertTrue(f.reel(g, g, g))
                self.assertEqual([down for t, down in g.events], [True, False])
                self.assertLessEqual(g.events[1][0] - g.events[0][0], .045)

    def test_faixa_clara_sem_peixe_nao_prende_ciclo(self):
        g = self.game
        self.assertIsNone(f.detect(g.light, tracking=True)["fish_x"])
        g.grab_region = lambda area: g.fish if g.t < .25 else g.light
        self.assertTrue(f.reel(g, g, g))
        self.assertLess(g.t, 2.)
        self.assertFalse(g.down)

    def test_lancamento_ignorado_repete_sem_contar_ciclo(self):
        g = self.game
        f.session(g, g)
        starts = [t for t, down in g.events if down]
        self.assertEqual(len(starts), 2)
        self.assertLess(starts[1], 5.)
        self.assertNotIn(("cycle", 1), self.messages)
        self.assertTrue(g.closed and not g.down)

    def test_minigame_congelado_nao_contabiliza_ciclo(self):
        g = self.game
        g.image = g.fish
        f.session(g, g)
        self.assertLess(g.t, 25.)
        self.assertTrue(g.closed and not g.down)
        self.assertNotIn(("cycle", 1), self.messages)

    def test_perda_breve_e_peixe_lento(self):
        g = self.game
        def frame(area):
            if .2 < g.t < .35:
                return g.light
            if g.t > 12:
                return g.empty
            return np.roll(g.fish, int(g.t * 2), axis=1)
        g.grab_region = frame
        self.assertTrue(f.reel(g, g, g))
        self.assertGreater(g.t, 12.)
        self.assertFalse(g.down)

    def test_shake_ignora_flash_e_continua_ate_reel(self):
        g = self.game
        def frame(area):
            if g.t < .025 or .27 < g.t < .29 or g.t >= .85:
                return g.fish
            return g.light
        g.grab_region = frame
        self.assertTrue(f.shake(g, g, g))
        self.assertGreaterEqual(len(g.keys), 6)
        self.assertTrue(all(key == 28 and .1 <= t < .85 for t, key in g.keys))
        self.assertGreater(g.keys[-1][0], .70)
        self.assertLess(g.t, .95)

    def test_shake_faixa_estreita_longe_do_peixe_por_80ms(self):
        g = self.game
        narrow = g.empty.copy()
        narrow[20:60, 100:123] = 240
        narrow[8:72, 300:308] = f.CFG["fish_rgb"]
        self.assertIsNotNone(f.detect(narrow)["fish_x"])
        g.grab_region = lambda area: narrow if g.t < .08 or g.t >= .5 else g.empty
        self.assertTrue(f.shake(g, g, g))
        self.assertGreaterEqual(len(g.keys), 3)
        self.assertTrue(all(t < .5 for t, key in g.keys))
        self.assertLess(g.t, .67)

    def test_pausa_durante_confirmacao_nao_envia_enter(self):
        g = self.game
        g.image = g.fish
        def pause(delay):
            g.stopped = True
            return True
        g.wait = pause
        self.assertFalse(f.shake(g, g, g))
        self.assertFalse(g.keys)

    def test_shake_contagem_preservada_apos_flash(self):
        g = self.game
        f.CFG.update(shake_mode="count", shake_presses=3, reel_wait_timeout=.2)
        g.grab_region = lambda area: g.fish if g.t < .02 else g.empty
        self.assertFalse(f.shake(g, g, g))
        self.assertEqual(len(g.keys), 3)

    def test_shake_apos_pesca_mesmo_sem_subida(self):
        g = self.game
        f.CFG.update(infinite=False, cycle_limit=2, after_catch_wait=0.)
        casts = []
        def frame(area):
            if area == f.CFG["cast_region"]:
                if not casts or casts[-1] != g.events[-1][0]:
                    casts.append(g.events[-1][0])
                return g.empty
            age = g.t - casts[-1]
            return g.fish if 1.15 < age < 1.65 else g.empty
        g.grab_region = frame
        f.session(g, g)
        self.assertEqual(len(casts), 2)
        self.assertEqual(self.messages.count(("cycle", 1)), 2)
        self.assertTrue(any(t > casts[1] for t, key in g.keys if key == 28))

    def test_reel_sem_nenhuma_leitura_nao_conta_captura(self):
        g = self.game
        self.assertFalse(f.reel(g, g, g))
        self.assertFalse(g.down)

    def test_modo_tempo_preserva_shake_longo(self):
        g = self.game
        f.CFG.update(cast_mode="time", infinite=False, cycle_limit=1)
        g.grab_region = lambda area: g.fish if 7 < g.t < 8 else g.empty
        f.session(g, g)
        self.assertEqual(self.messages.count(("cycle", 1)), 1)
        self.assertEqual(sum(t < 7 and down for t, down in g.events), 1)

    def test_limite_de_recolhimento_transitorio(self):
        g = self.game
        f.CFG.update(reel_timeout=1., infinite=False, cycle_limit=1, cast_mode="time")
        g.grab_region = lambda area: g.fish if g.t < 3 else g.empty
        f.session(g, g)
        self.assertEqual(self.messages.count(("cycle", 1)), 1)
        self.assertTrue(g.closed and not g.down)

    def test_segundo_lancamento_ignorado_e_terceiro_aceito(self):
        g = self.game
        f.CFG.update(infinite=False, cycle_limit=2)
        casts = []
        def frame(area):
            if area == f.CFG["cast_region"]:
                if not casts or g.t - casts[-1] > 1.:
                    casts.append(g.t)
                return g.empty
            age = g.t - casts[-1]
            return g.fish if len(casts) in (1, 3) and 1.1 < age < 1.8 else g.empty
        g.grab_region = frame
        f.session(g, g)
        self.assertEqual(len(casts), 3)
        self.assertLess(casts[2] - casts[1], 5.)
        self.assertEqual(self.messages.count(("cycle", 1)), 2)
        self.assertTrue(g.closed and not g.down)

    def test_minigame_tardio_sem_lancamento_extra(self):
        g = self.game
        f.CFG.update(infinite=False, cycle_limit=1)
        g.grab_region = lambda area: g.fish if 3.7 < g.t < 5 else g.empty
        f.session(g, g)
        self.assertEqual(self.messages.count(("cycle", 1)), 1)
        self.assertEqual(sum(value == "Lançamento" for kind, value in self.messages
                             if kind == "phase"), 1)

    def test_falha_temporaria_da_captura_durante_clique(self):
        g = self.game
        f.CFG.update(infinite=False, cycle_limit=1)
        def frame(area):
            if area == f.CFG["cast_region"]:
                raise f.CaptureError("KWin")
            self.assertEqual(g.events[:2], [(0., True), (0., False)])
            return g.fish if g.t < 1.5 else g.empty
        g.grab_region = frame
        f.session(g, g)
        self.assertEqual(self.messages.count(("cycle", 1)), 1)
        self.assertTrue(g.closed and not g.down)

    def test_pausa_manual_durante_recuperacao(self):
        g = self.game
        def wait(delay):
            g.t += delay
            if delay == .45:
                g.stopped = True
            return g.stopped
        g.wait = wait
        f.session(g, g)
        self.assertTrue(g.closed and g.stopped and not g.down)
        self.assertEqual([v for t, v in g.events], [True, False])

    def test_captura_indisponivel_nao_repete_cliques(self):
        g = self.game
        def failed(area):
            raise f.CaptureError("KWin")
        g.grab_region = failed
        f.session(g, g)
        self.assertTrue(g.closed and not g.down)
        self.assertEqual([v for t, v in g.events], [True, False])
        self.assertNotIn(("cycle", 1), self.messages)

    def test_limite_com_leituras_parciais_nao_espera_shake_de_30s(self):
        g = self.game
        f.CFG.update(rod="merlin", shake_timeout=30, cast_hold_max=1.5)
        def frame(area):
            g.wait(.02)
            return g.empty
        g.grab_region = frame
        with patch.object(f.lancamento, "track", return_value=(1, 1, 9, 70)), \
                patch.object(f.lancamento, "fill", side_effect=lambda *args: min(.51, .2 + g.t * .5)):
            f.session(g, g)
        starts = [t for t, down in g.events if down]
        self.assertTrue(any("limite de segurança" in msg for k, msg in self.messages if k == "log"))
        self.assertEqual(len(starts), 2)
        self.assertLess(starts[1], 5.)
        self.assertNotIn(("cycle", 1), self.messages)

    def test_barra_estatica_apos_ciclo_relanca_sem_shake_longo(self):
        g = self.game
        f.CFG.update(rod="merlin", infinite=False, cycle_limit=2, after_catch_wait=0.)
        starts = []
        def frame(area):
            if area == f.CFG["cast_region"]:
                if not starts or g.events[-1][0] != starts[-1]:
                    starts.append(g.events[-1][0])
                g.wait(.02)
                return g.empty
            g.wait(.04)
            return g.fish if len(starts) in (1, 3) and g.t - starts[-1] < 1.8 else g.empty
        g.grab_region = frame
        def level(*args):
            return .42 if len(starts) == 2 else min(1., g.t - starts[-1])
        with patch.object(f.lancamento, "track", return_value=(1, 1, 9, 70)), \
                patch.object(f.lancamento, "fill", side_effect=level):
            f.session(g, g)
        self.assertEqual(len(starts), 3)
        self.assertLess(starts[2] - starts[1], 1.6)
        self.assertAlmostEqual(starts[1], 2.1, delta=.12)
        self.assertEqual(self.messages.count(("cycle", 1)), 2)
        self.assertFalse(g.down)
