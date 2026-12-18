"""Releases locais de teste. Nenhuma conexão nem reinicialização real."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import atualizacao as a


class Update(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.settings = self.root / "ajustes.json"
        self.settings.write_bytes(b"perfil")
        self.zip = io.BytesIO()
        with zipfile.ZipFile(self.zip, "w") as z:
            prefix = "" if a.WINDOWS else "Fisch-Linux/"
            for name in a.FILES:
                z.writestr(prefix+name, 'VERSION = "9999.1.1"')
            z.writestr(prefix+"ajustes.json", "reset")
            z.writestr("../escape.py", "anything")
        self.body = self.zip.getvalue()
        self.digest = hashlib.sha256(self.body).hexdigest()
        self.release = ("v9999.1.1", len(self.body), self.digest)

    def test_versao_e_digest(self):
        asset = dict(name=a.ASSET, size=len(self.body), digest="sha256:"+self.digest)
        data = dict(tag_name="v9999.1.1", assets=[asset])
        with patch.object(a, "fetch", side_effect=lambda url: io.BytesIO(json.dumps(data).encode())):
            self.assertEqual(a.check(), self.release)
            data.update(prerelease=True)
            self.assertIsNone(a.check())
            data.update(prerelease=False, tag_name="v"+a.VERSION)
            self.assertIsNone(a.check())
            data.update(tag_name="v9999.1.1")
            asset["digest"] = None
            with self.assertRaises(ValueError):
                a.check()
        self.assertGreater(a.version("v2026.12.17.10"), a.version("v2026.12.17.9"))

    def test_aplica_apenas_codigo_ao_reiniciar(self):
        with patch.object(a, "fetch", return_value=io.BytesIO(self.body)), patch.object(a, "launch") as launch:
            pending = a.download(self.root, self.release)
            self.assertFalse((self.root/"fisch.py").exists())
            launch.assert_not_called()
            a.restart(pending)
            launch.assert_called_once()
        self.assertTrue((self.root/"fisch.py").exists())
        self.assertFalse((self.root/"escape.py").exists())
        self.assertEqual(self.settings.read_bytes(), b"perfil")

    def test_arquivo_alterado_ou_incompleto(self):
        for data in (self.body[:-1], bytes(len(self.body)), self.body+b"!"):
            with patch.object(a, "fetch", return_value=io.BytesIO(data)):
                with self.assertRaises(ValueError):
                    a.download(self.root, self.release)
        self.assertEqual(list(self.root.iterdir()), [self.settings])

    def test_reverte_falha_ao_abrir(self):
        original = self.root/"fisch.py"
        original.write_bytes(b"original")
        with patch.object(a, "fetch", return_value=io.BytesIO(self.body)), patch.object(a, "launch", side_effect=OSError):
            with self.assertRaises(OSError):
                a.restart(a.download(self.root, self.release))
        self.assertEqual(original.read_bytes(), b"original")
        self.assertFalse((self.root/"hud.py").exists())
        self.assertEqual(self.settings.read_bytes(), b"perfil")

    def test_portatil_aguarda_desbloqueio(self):
        stage = self.root/".fisch-update-12345678"
        stage.mkdir()
        target = self.root/"Meu Fisch.exe"
        target.write_bytes(b"antigo")
        exe = stage/"Fisch.exe"
        exe.write_bytes(b"novo")
        replace = a.os.replace
        attempts = []
        def retry(src, dest):
            attempts.append(src)
            if len(attempts) == 1:
                raise PermissionError
            replace(src, dest)
        with patch.object(a.os, "replace", retry), patch.object(a, "launch") as launch:
            a.finish_windows(exe, target.name)
            launch.assert_called_once_with([str(target), "--clean-update", stage.name])
        self.assertEqual(target.read_bytes(), b"novo")
        self.assertEqual(self.settings.read_bytes(), b"perfil")
        a.cleanup_windows(self.root, stage.name)
        self.assertFalse(stage.exists())
