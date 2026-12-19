"""Testes da HUD com relógio controlado, sem teclado nem cliques reais."""
import os
import unittest
from copy import deepcopy
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import fisch
import hud


class Metricas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = hud.W.QApplication.instance() or hud.W.QApplication([])

    def setUp(self):
        self.now = 100.
        self.enterContext(patch.object(hud, "monotonic", lambda: self.now, create=True))
        self.enterContext(patch.object(hud.evdev, "list_devices", return_value=[]))
        self.enterContext(patch.multiple(fisch, report=None, CFG=deepcopy(fisch.DEFAULTS)))
        self.window = hud.Window(fisch)
        self.window.timer.stop()
        self.addCleanup(self.window.close)

    def start(self):
        self.window.busy = True
        self.window.stop.clear()
        fisch.report("started", self.now)
        self.window.poll()

    def test_retomada_pendente_aguarda_fim_da_sessao(self):
        from unittest.mock import Mock
        w = self.window
        w.busy = True
        w.stop.clear()
        with patch.object(w, "devices", [Mock()]), patch.object(w, "isActiveWindow", return_value=False), \
                patch.object(w, "begin") as begin:
            w.toggle()
            self.assertTrue(w.stop.is_set())
            w.toggle()
            begin.assert_not_called()
            fisch.report("done", self.now)
            w.process_messages()
            begin.assert_called_once_with(False)

    def test_um_f8_em_dois_dispositivos(self):
        from unittest.mock import Mock
        w = self.window
        event = Mock(type=1, value=1, code=w.codes[0])
        event.timestamp.return_value = 42.
        devices = [Mock(), Mock()]
        for d in devices:
            d.read.return_value = [event]
        with patch.object(w, "devices", devices), patch.object(w, "toggle") as toggle:
            w.poll()
            toggle.assert_called_once_with()

    def test_prepara_input_sem_enviar_comandos(self):
        from unittest.mock import Mock
        device = Mock()
        with patch.object(fisch, "Input", return_value=device) as create:
            fisch.warmup()
            try:
                self.assertIs(fisch._prepared.result(timeout=2.), device)
                self.assertIs(fisch.session_input(), device)
                create.assert_called_once()
                device.hold.assert_not_called()
                device.tap.assert_not_called()
                fisch.prepare_input()
            finally:
                fisch.cooldown()
            self.assertEqual(create.call_count, 2)
            device.close.assert_called_once()

    def test_pausa_retomada_e_media(self):
        w = self.window
        self.assertEqual(w.elapsed.text(), "00:00:00")
        self.assertEqual(w.rate.text(), "0,00")
        self.start()
        self.now += 60
        for _ in range(5):
            fisch.report("cycle", 1)
        w.poll()
        self.assertEqual((w.total.text(), w.elapsed.text(), w.rate.text()), ("5", "00:01:00", "5,00"))
        w.toggle()
        self.now += 80
        fisch.report("done", self.now)
        w.poll()
        self.assertEqual((w.elapsed.text(), w.rate.text()), ("00:01:00", "5,00"))
        self.start()
        self.now += 60
        w.poll()
        self.assertEqual((w.elapsed.text(), w.rate.text()), ("00:02:00", "2,50"))
        hud.set_language("en_US")
        fisch.CFG["language"] = "en_US"
        w.refresh_text()
        self.assertEqual(w.rate.text(), "2.50")

    def test_zerar_sem_alterar_limite(self):
        w = self.window
        self.start()
        self.now += 18
        fisch.report("cycle", 1)
        w.reset.click()
        w.poll()
        self.assertEqual(w.session_cycles, 1)
        self.assertEqual((w.total.text(), w.elapsed.text(), w.rate.text()), ("0", "00:00:00", "0,00"))
        self.now += 30
        fisch.report("cycle", 1)
        fisch.report("done", self.now)
        self.now += 5
        w.poll()
        self.assertEqual((w.elapsed.text(), w.rate.text()), ("00:00:30", "2,00"))
        w.reset.click()
        self.now += 100
        w.poll()
        self.assertEqual((w.total.text(), w.elapsed.text(), w.rate.text()), ("0", "00:00:00", "0,00"))

    def test_inicio_apos_preparacao_e_parada_automatica(self):
        w = self.window
        def session(stop, navigate):
            self.now += 90061.25
            fisch.report("cycle", 1)
        def wait(delay):
            self.now += delay
            return False
        with patch.object(fisch, "session", session), patch.object(w.stop, "wait", wait):
            w.worker(10)
        self.now += 9
        w.poll()
        self.assertEqual(w.elapsed.text(), "25:01:01")
        self.assertEqual(w.total.text(), "1")

    def test_atualizacao_pela_hud(self):
        import tempfile
        from pathlib import Path
        from PyQt6.QtTest import QTest
        w = self.window
        dialog = hud.Settings(w)
        dialog.show()
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        stage = temp/".fisch-update-test"
        stage.mkdir()
        def click():
            dialog.update_button.click()
            for i in range(100):
                if not w.updating:
                    return
                QTest.qWait(10)
            self.fail("Consulta não retornou")
        release = ("v9999.1.1", 1024, "0"*64)
        with patch.object(hud.atualizacao, "check", side_effect=[OSError("offline"), None, release]), \
             patch.object(hud.atualizacao, "download", return_value=(stage, release[2])) as download:
            click()
            self.assertIsNone(dialog.release)
            self.assertTrue(dialog.isEnabled())
            click()
            self.assertIsNone(dialog.release)
            click()
            self.assertEqual(dialog.update_button.text(), hud.tr("Atualizar"))
            download.assert_not_called()
            click()
            self.assertEqual(dialog.update_button.text(), hud.tr("Reiniciar agora"))
            self.assertFalse(w.restart_requested)
            dialog.reject()
            dialog = hud.Settings(w)
            self.assertEqual(dialog.update_button.text(), hud.tr("Reiniciar agora"))
            click()
            self.assertTrue(w.restart_requested)
