"""Medições sintéticas. Nenhum teste usa a tela, arquivos ou dispositivos pessoais."""
from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import fisch as f
import hud
import fisica


def trace(right=4800, left=3600, drag=3., inverted=False):
    # Integração independente a 1 kHz, imagem a cada 10 ms e atraso de 40 ms.
    data = dict(frames=[], inputs=[])
    x = v = 0.
    commands = []
    for i in range(4600):
        direction = (i % 500 < 100 or 250 <= i % 500 < 365)
        if not commands or commands[-1] != direction:
            data["inputs"].append([i/1000, direction != inverted])
        commands.append(direction)
        if i % 10 == 0:
            data["frames"].append([i/1000, round(400+x), 100, 400])
        force = right if i >= 40 and commands[i-40] else -left
        v += (force - drag*v) / 1000
        x += v / 1000
    return data


class Model(unittest.TestCase):
    def test_recupera_fisica_assimetrica_e_atraso(self):
        for inverted in (False, True):
            model = fisica.fit([trace(inverted=inverted)], 1920, not inverted)
            self.assertAlmostEqual(model["right"], 4800, delta=500)
            self.assertAlmostEqual(model["left"], 3600, delta=400)
            self.assertAlmostEqual(model["drag"], 3, delta=.8)
            self.assertAlmostEqual(model["delay"], .04, delta=.01)
            self.assertGreater(model["score"], .85)

    def test_simulacao_frenagem_e_escala(self):
        model = dict(right=5000, left=4000, drag=0, delay=.03, screen=1920)
        self.assertEqual(fisica.advance(model, 400, False, .1), (20, 0))
        self.assertAlmostEqual(fisica.braking(model, 400, 1920), 32)
        self.assertAlmostEqual(fisica.braking(model, -500, 1920), -40)
        self.assertAlmostEqual(fisica.braking(model, 800, 3840), 64)
        model["drag"] = 3
        self.assertLess(fisica.braking(model, 400, 1920), 32)
        for controller in (f.Controller, f.PrecisionController):
            ctl = controller()
            ctl.model = model
            ctl.screen = 1920
            states = [ctl.step(400, 400, 80, i*.005) for i in range(500)]
            self.assertAlmostEqual(sum(states)/len(states), 4/9, delta=.02)

    def test_bloqueio_inicial_e_pescas_curtas(self):
        data = trace()
        for row in data["frames"][:120]:
            row[1] = data["frames"][120][1]
        short = dict(data, frames=data["frames"][:210],
                     inputs=[row for row in data["inputs"] if row[0] < 2.1])
        self.assertIsNone(fisica.fit([short], 1920, True))
        model = fisica.fit([short, short, short], 1920, True)
        self.assertAlmostEqual(model["right"], 4800, delta=500)
        self.assertAlmostEqual(model["left"], 3600, delta=400)

    def test_descarta_imagem_congelada_invertida_ou_curta(self):
        data = trace()
        self.assertIsNone(fisica.fit([data], 1920, False))
        self.assertIsNone(fisica.fit([dict(data, frames=data["frames"][:15])], 1920, True))
        for frame in data["frames"]:
            frame[1] = 400
        self.assertIsNone(fisica.fit([data], 1920, True))


class Game:
    w, h = 1920, 1080

    def __init__(self, frame=.016, delay=.04, right=4800, left=3600):
        self.t = self.speed = 0.
        self.x = 400.
        self.frame, self.delay = frame, delay
        self.right, self.left = right, left
        self.down = self.closed = self.cancel = False
        self.events = []

    def is_set(self):
        return self.cancel

    def monotonic(self):
        return self.t

    def hold(self, down):
        if down != self.down:
            self.events.append((self.t, down))
            self.down = down

    def close(self):
        self.hold(False)
        self.closed = True

    def wait(self, delay):
        for i in range(round(delay*1000)):
            pressed = next((d for t, d in reversed(self.events) if t+self.delay <= self.t), False)
            if self.t > .45:
                self.speed += ((self.right if pressed else -self.left) - 3*self.speed) / 1000
                self.x += self.speed / 1000
                if not 80 < self.x < 720:
                    self.x = min(720, max(80, self.x))
                    self.speed = 0.
            self.t += .001
        return self.cancel

    def grab_region(self, area):
        import numpy as np
        self.wait(self.frame - .004)
        frame = np.zeros((80, 800, 3), np.uint8)
        x = round(self.x)
        frame[20:60, x-60:x+60] = 240
        frame[8:72, 396:404] = [67, 75, 91]
        return frame


class Calibration(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.game = g = Game()
        self.messages = []
        self.enterContext(patch.multiple(
            f, time=g, Input=lambda: g, Screen=lambda: g, SETTINGS=self.directory/"config.json",
            report=lambda k, v: self.messages.append((k, v)), CFG=dict(deepcopy(f.DEFAULTS), rod="general")))

    def test_coleta_por_imagem_e_registro_local(self):
        g = self.game
        f.calibrate_physics(g, None, "default", "Vara A")
        self.assertTrue(g.closed and not g.down)
        path, = (self.directory/"calibracoes").glob("*.json")
        record = json.loads(path.read_text())
        self.assertEqual(record["label"], "Vara A")
        self.assertEqual(record["status"], "valid")
        trial = record["trials"][0]
        self.assertGreater(trial["tracking"]["frames"], 20)
        self.assertTrue(any(d["reason"] == "probe" for d in trial["decisions"]))
        guided = [d for d in trial["decisions"] if "predicted_bar" in d]
        self.assertEqual(len(guided), trial["tracking"]["frames"])
        for d in guided:
            self.assertAlmostEqual(d["predicted_fish"] - d["predicted_bar"], d["predicted_error"])
        self.assertGreaterEqual(trial["motion_start"], .45)
        self.assertGreaterEqual(trial["tracking"]["intervals"][0][0], trial["motion_start"])
        self.assertAlmostEqual(trial["frames"][-1][0] - trial["motion_start"], 6., delta=.04)
        self.assertFalse(f.CFG["precision"])
        from PIL import Image
        self.assertGreater(len(record["screenshots"]), 2)
        for shot in record["screenshots"]:
            with Image.open(path.parent / shot["file"]) as image:
                self.assertEqual(image.size, (800, 80))
        self.assertGreater(len(record["trials"][0]["inputs"]), 12)
        self.assertIn(("physics", ("default", record["model"])), self.messages)
        self.assertAlmostEqual(record["model"]["right"], g.right, delta=700)
        self.assertAlmostEqual(record["model"]["left"], g.left, delta=600)
        self.assertFalse(f.SETTINGS.exists())

    def test_lanca_faz_shake_e_para_apos_tres_tentativas_fracas(self):
        g = self.game
        g.grab_region = lambda area: None
        f.CFG.update(cast_mode="time", cast_hold=.2)
        with patch.object(f, "detect", return_value=None), patch.object(f, "shake", return_value=True) as shake:
            f.calibrate_physics(g, None, "default", "Vara A")
        self.assertEqual(shake.call_count, 3)
        self.assertEqual(sum(pressed for _, pressed in g.events), 3)
        self.assertTrue(g.closed and not g.down)
        self.assertFalse(any(k in ("physics", "cycle") for k, _ in self.messages))

    def test_shake_sem_reel_preserva_diagnostico(self):
        import numpy as np
        g = self.game
        g.grab_region = lambda area: np.zeros((80, 800, 3), np.uint8)
        f.CFG.update(cast_mode="time", cast_hold=.2, shake_timeout=.03, shake_start_delay=.01)
        with patch.object(g, "tap", create=True), patch.object(g, "e", create=True):
            f.calibrate_physics(g, None, "default", "A")
        path, = (self.directory/"calibracoes").glob("*.json")
        record = json.loads(path.read_text())
        self.assertEqual(record["status"], "no_reel")
        self.assertEqual(len(record["attempts"]), 3)
        self.assertTrue(any(item["stage"] == "shake" for item in record["screenshots"]))
        self.assertFalse(any(k == "physics" for k, _ in self.messages))

    def test_registra_falha_antes_do_reel(self):
        with patch.object(f, "Screen", side_effect=f.CaptureError("KWin")):
            with self.assertRaises(f.CaptureError):
                f.calibrate_physics(self.game, None, "default", "A")
        path, = (self.directory/"calibracoes").glob("*.json")
        record = json.loads(path.read_text())
        self.assertEqual(record["status"], "error")
        self.assertEqual(record["stage"], "screen")
        self.assertFalse(record["model"])

    def test_pausa_ou_erro_durante_clique(self):
        for error in (False, True):
            g = Game()
            def grab(area):
                if g.down:
                    if error:
                        raise f.CaptureError("KWin")
                    g.cancel = True
                return Game.grab_region(g, area)
            g.grab_region = grab
            with patch.multiple(f, time=g, Input=lambda: g, Screen=lambda: g):
                if error:
                    with self.assertRaises(f.CaptureError):
                        f.calibrate_physics(g, None, "default", "A")
                else:
                    f.calibrate_physics(g, None, "default", "A")
            self.assertTrue(g.closed and not g.down)
            self.assertFalse(any(k == "physics" for k, v in self.messages))


class Interface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = hud.W.QApplication.instance() or hud.W.QApplication([])

    def setUp(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(hud.evdev, "list_devices", return_value=[]))
        self.enterContext(patch.multiple(f, SETTINGS=directory/"ajustes.json",
                                         CFG=deepcopy(f.DEFAULTS), report=None))
        self.w = hud.Window(f)
        self.w.timer.stop()
        self.addCleanup(self.w.close)
        self.model = fisica.fit([trace()], 1920, True)

    def test_navegacao_ajustes_antigos_e_reabertura(self):
        f.SETTINGS.write_text('{"nav_key_once": false}')
        hud.load_settings(f)
        dialog = hud.Settings(self.w)
        field = dialog.fields["key_navigation"]
        self.assertEqual(field.currentData(), "KEY_BACKSLASH")
        self.assertFalse(field.isEnabled())
        dialog.fields["nav_key_once"].setChecked(True)
        self.assertTrue(field.isEnabled())
        field.setCurrentIndex(field.findData("KEY_P"))
        dialog.save()
        f.CFG.update(key_navigation="KEY_BACKSLASH", nav_key_once=False)
        hud.load_settings(f)
        self.assertEqual(f.CFG["key_navigation"], "KEY_P")
        self.assertTrue(f.CFG["nav_key_once"])
        for key in ("KEY_ENTER", f.CFG["key_toggle"], f.CFG["key_quit"]):
            with self.assertRaises(ValueError):
                hud.validate(dict(f.CFG, key_navigation=key), f.DEFAULTS)

    def test_padrao_perfil_comparacao_e_reabertura(self):
        w = self.w
        w.save_physics("default", self.model)
        editor = hud.PresetEditor(w)
        self.assertFalse(editor.own.isChecked())
        editor.name.setText("Coral")
        editor.own.setChecked(True)
        editor.save()
        self.assertEqual(fisica.selected(f.CFG), self.model)
        dialog = hud.PhysicsDialog(w)
        self.assertEqual(dialog.target.currentData(), "custom:Coral")
        self.assertFalse(dialog.arm.isEnabled())
        dialog.reject()
        other = dict(self.model, right=3000)
        w.save_physics("custom:Coral", other)
        before = f.SETTINGS.read_bytes()
        w.save_physics("compare", dict(other, left=2000))
        self.assertEqual(f.SETTINGS.read_bytes(), before)
        f.CFG.update(deepcopy(f.DEFAULTS))
        hud.load_settings(f)
        self.assertEqual(fisica.selected(f.CFG), other)
        self.assertEqual(f.CFG["physics"], self.model)
        self.assertEqual(fisica.selected(dict(f.CFG, rod="merlin")), self.model)
        self.assertFalse(fisica.selected(dict(f.CFG, use_physics=False)))
        editor = hud.PresetEditor(w, "custom:Coral")
        editor.own.setChecked(False)
        editor.name.setText("Coral 2")
        editor.save()
        self.assertEqual(fisica.selected(f.CFG), self.model)
        self.assertEqual(f.CFG["presets"]["custom:Coral 2"]["physics"], other)

    def test_salvar_e_calibrar_seleciona_perfil(self):
        w = self.w
        editor = hud.PresetEditor(w)
        editor.name.setText("Azul")
        with patch.object(w, "physics_dialog") as open_dialog:
            editor.measure.click()
            self.app.processEvents()
            open_dialog.assert_called_once()
        self.assertEqual(f.CFG["rod"], "custom:Azul")
        dialog = hud.PhysicsDialog(w)
        self.assertEqual(dialog.target.currentData(), "custom:Azul")
        dialog.reject()

    def test_fisica_distribuida(self):
        default = f.DEFAULTS["physics"]
        self.assertTrue(fisica.valid(default))
        self.assertEqual(default["screen"], 1920)
        self.assertAlmostEqual(default["delay"], .055)
        self.assertAlmostEqual(default["right"], 663.0803890848186)
        self.assertAlmostEqual(default["left"], 622.927131211095)
        self.assertEqual(fisica.selected(f.CFG), default)

    def test_fisica_vazia_e_opcao_desativada(self):
        for active in (False, True):
            data = dict(physics={}, use_physics=active, cycle_limit=27)
            f.SETTINGS.write_text(json.dumps(data), encoding="utf-8")
            hud.load_settings(f)
            self.assertTrue(fisica.valid(f.CFG["physics"]))
            self.assertEqual(f.CFG["cycle_limit"], 27)
            self.assertEqual(fisica.selected(f.CFG), f.DEFAULTS["physics"] if active else {})

    def test_restaurar_fisica_so_ao_salvar_e_preservar_perfil(self):
        profile = dict(rgb=[200]*3, end=None, tol=3, own_physics=True,
                       physics=dict(self.model, left=1350))
        f.CFG.update(physics=self.model, presets={"custom:A": profile}, rod="custom:A")
        for save in (False, True):
            dialog = hud.Settings(self.w)
            dialog.populate(f.DEFAULTS)
            if save:
                dialog.save()
            else:
                dialog.reject()
                self.assertEqual(f.CFG["physics"], self.model)
        hud.load_settings(f)
        self.assertTrue(fisica.valid(f.DEFAULTS["physics"]))
        self.assertEqual(f.CFG["physics"], f.DEFAULTS["physics"])
        self.assertEqual(fisica.selected(f.CFG), profile["physics"])
        self.assertEqual(f.CFG["presets"]["custom:A"], profile)

    def test_ajustes_antigos_e_validacao(self):
        old = dict(f.CFG, precision=True, cycle_limit=17)
        del old["physics"], old["use_physics"]
        f.SETTINGS.write_text(json.dumps(old))
        hud.load_settings(f)
        self.assertEqual(f.CFG["cycle_limit"], 17)
        self.assertTrue(fisica.valid(fisica.selected(f.CFG)))
        self.assertEqual(fisica.selected(f.CFG), f.DEFAULTS["physics"])
        for bad in (None, True, [], dict(self.model, left=-1), dict(self.model, delay=float("nan"))):
            with self.assertRaises(ValueError):
                hud.validate(dict(f.CFG, physics=bad), f.DEFAULTS)
            with self.assertRaises(ValueError):
                hud.validate_presets({"custom:C": dict(rgb=[1]*3, end=None, tol=0, physics=bad)})

    def test_atalho_aguarda_e_inicia_so_calibracao(self):
        w = self.w
        from types import SimpleNamespace
        from unittest.mock import Mock
        device = Mock()
        device.name = "keyboard"
        device.capabilities.return_value = {1: [65, 66, 68]}
        with patch.object(hud.evdev, "list_devices", return_value=["test"]), \
             patch.object(hud.evdev, "InputDevice", return_value=device):
            w.refresh_keys()
        device.read.return_value = [SimpleNamespace(type=1, value=1, code=65)]
        with patch.object(hud.threading, "Thread") as thread:
            w.poll()
            thread.assert_not_called()
            w.physics_button.click()
            self.assertTrue(w.armed and w.busy)
            w.poll()
            w.poll()
            thread.assert_called_once_with(target=w.worker, args=(0,), daemon=True)
        with patch.object(f, "calibrate_physics") as run, patch.object(f, "session") as normal:
            w.worker(0)
            run.assert_called_once_with(w.stop, w.navigate, "default", "Normal")
            normal.assert_not_called()
        w.process_messages()
        self.assertFalse(w.armed or w.busy)
        self.assertEqual((w.cycles, w.active_seconds), (0, 0))
        self.assertTrue(w.physics_button.isEnabled())

    def test_f7_wayland_sem_indicador_de_janela_minimizada(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        w = self.w
        device = Mock()
        device.read.return_value = [SimpleNamespace(type=1, value=1, code=w.physics_code)]
        w.devices.append(device)
        with patch.object(w, "isMinimized", return_value=False), \
             patch.object(w, "isActiveWindow", return_value=True) as active, \
             patch.object(hud.threading, "Thread") as thread:
            # Com o foco de volta na HUD, o F7 não pode iniciar a pesca.
            w.begin(True, ("default", "A"), True)
            w.poll()
            self.assertFalse(w.armed or w.busy)
            thread.assert_not_called()
            # No KWin o foco sai, mas o estado minimizado volta a False.
            w.begin(True, ("default", "A"), True)
            active.return_value = False
            w.poll()
            w.poll()
            thread.assert_called_once_with(target=w.worker, args=(0,), daemon=True)
            self.assertFalse(w.armed)
            f.report("done", 0.)
            w.process_messages()

    def test_fluxo_completo_f7_lancamento_shake_reel_e_ajustes(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        import numpy as np
        w = self.w
        f.CFG.update(rod="general", cast_mode="time", cast_hold=.2, shake_start_delay=.02)
        g = Game()
        g.e = SimpleNamespace(KEY_ENTER=28)
        g.tap = Mock()
        g.grab_region = lambda area: (Game.grab_region(g, area) if g.tap.called
                                      else np.zeros((80, 800, 3), np.uint8))
        device = Mock()
        device.name = "keyboard"
        device.capabilities.return_value = {1: [65, 66, 68]}
        device.read.return_value = [SimpleNamespace(type=1, value=1, code=65)]
        with patch.object(hud.evdev, "list_devices", return_value=["test"]), \
             patch.object(hud.evdev, "InputDevice", return_value=device):
            w.refresh_keys()
        w.physics_button.click()
        with patch.object(hud.threading, "Thread") as thread:
            w.poll()
            task = thread.call_args.kwargs
        with patch.multiple(f, time=g, Input=lambda: g, Screen=lambda: g), \
             patch.object(w, "stop", g):
            task["target"](*task["args"])
            w.process_messages()
        self.assertTrue(g.closed and not g.down)
        self.assertEqual(g.events[0], (0., True))
        g.tap.assert_called_once_with(28)
        saved = json.loads(f.SETTINGS.read_text())
        self.assertTrue(fisica.valid(saved["physics"]))
        self.assertFalse(saved["precision"])
        self.assertFalse(w.busy)

    def test_cancelar_antes_do_atalho_ou_durante_espera(self):
        w = self.w
        w.begin(True, ("default", "A"), True)
        w.request_stop()
        w.process_messages()
        self.assertFalse(w.busy or w.armed)
        with patch.object(hud.threading, "Thread") as thread:
            w.begin(True, ("default", "A"))
            thread.assert_called_once_with(target=w.worker, args=(5,), daemon=True)
        w.request_stop()
        with patch.object(f, "calibrate_physics") as run:
            w.worker(5)
            run.assert_not_called()
        w.process_messages()
        self.assertFalse(w.busy)
