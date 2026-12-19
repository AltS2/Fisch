"""Interface local, ajustes persistentes e atalhos do Fisch."""
import json
import math
import os
import queue
import sys
import textwrap
import threading
import time
from pathlib import Path
from time import monotonic

import fisica
import atualizacao
import shutil
import hotbar
from idioma import help_text, set_language, tr

import evdev
from PyQt6 import QtCore as C, QtGui as G, QtWidgets as W

GROUPS = {
    "Lançamento": {
        "cast_mode": "Detecção",
        "cast_region": "Área de busca / barra · x, y, largura, altura",
        "cast_target": "Altura desejada · fração de 0 a 1",
        "cast_advance": "Antecipação da soltura (s)",
        "cast_hold": "Tempo fixo ou reserva (s)",
        "cast_hold_max": "Limite de segurança (s)",
        "cast_rgb": "Cor do alvo · R, G, B",
        "cast_tol": "Tolerância da cor",
        "cast_min_px": "Mínimo de pixels da cor",
    },
    "Shake": {
        "shake_mode": "Envio de Enter",
        "nav_key_once": "Alternar navegação da interface a cada Shake",
        "key_navigation": "Tecla de navegação",
        "shake_start_delay": "Espera antes do primeiro Enter (s)",
        "shake_interval": "Intervalo entre Enters (s)",
        "shake_timeout": "Limite no modo contínuo (s)",
        "shake_presses": "Quantidade no modo fixo",
        "reel_wait_timeout": "Espera após o último Enter (s)",
    },
    "Visão": {
        "reel_region": "Área da pesca · x, y, largura, altura",
        "bar_min_value": "Brilho mínimo da barra",
        "bar_max_spread": "Diferença máxima entre canais",
        "bar_min_col_px": "Pixels brancos por coluna",
        "bar_gap_px": "Lacuna tolerada (px)",
        "bar_min_width": "Largura mínima (px)",
        "fish_rgb": "Cor do peixe · R, G, B",
        "fish_tol": "Tolerância da cor do peixe",
        "fish_min_col_px": "Pixels do peixe por coluna",
        "screen_offset": "Origem do monitor · x, y (px)",
    },
    "Controle": {
        "precision": "Precisão máxima",
        "predictive": "Controle preditivo (MPC)",
        "use_physics": "Usar física calibrada",
        "hold_moves_right": "Segurar move a barra para a direita",
        "lead": "Antecipação do movimento (s)",
        "deadband_px": "Margem central (px)",
        "deadband_frac": "Margem proporcional · fração de 0 a 1",
        "vel_window": "Janela de velocidade (s)",
        "loop_sleep": "Pausa entre leituras (s)",
        "gap_keep": "Manter clique sem imagem (s)",
        "reel_timeout": "Limite do minigame (s)",
    },
    "HUD": {"language": "Idioma", "theme": "Tema"},
    "Ciclo": {
        "key_toggle": "Iniciar / pausar",
        "key_quit": "Sair",
        "start_delay": "Espera ao iniciar pelo botão (s)",
        "reel_end_grace": "Confirmar fim da pesca sem barra (s)",
        "after_catch_wait": "Pausa extra antes do lançamento (s)",
        "max_fails": "Limite de falhas seguidas",
    },
}
# Uma tecla simples, com o mesmo identificador no evdev e no Win32.
NAV_KEYS = ["BACKSLASH", "SLASH", "SEMICOLON", "APOSTROPHE", "LEFTBRACE",
            "RIGHTBRACE", "GRAVE", "COMMA", "DOT", "MINUS", "EQUAL", "TAB",
            "SPACE", "BACKSPACE", "ESC", "CAPSLOCK", "UP", "DOWN", "LEFT", "RIGHT",
            "HOME", "END", "INSERT", "DELETE", "PAGEUP", "PAGEDOWN",
            *"ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", *("F"+str(i) for i in range(1, 13)),
            *("KP"+str(i) for i in range(10))]

OPTIONS = {
    "key_navigation": {"KEY_"+k: (r"\ (Backslash)" if k == "BACKSLASH" else k) for k in NAV_KEYS},
    "theme": {"blue": "Azul", "amoled": "AMOLED", "white": "Branco"},
    "rod": {"normal": "Normal", "merlin": "Merlin's Staff", "general": "Geral"},
    "language": {"pt_BR": "Português (Brasil)", "en_US": "English"},
    "cast_mode": {"auto": "Automática", "manual": "Barra marcada", "color": "Cor no topo", "time": "Tempo fixo"},
    "shake_mode": {"until_reel": "Até aparecer a barra", "count": "Quantidade fixa"},
}
ICON = str(Path(__file__).with_name("fisch.svg"))
STYLE = """
QWidget {color:#e1eef5; font: 10pt 'Noto Sans';}
QDialog,QMainWindow {background:#101b27;}
QLabel#title {font-size:19pt; font-weight:700;}
QLabel#count {font-size:21pt; font-weight:700; color:#64e4cd;}
QLabel:disabled,QAbstractSpinBox:disabled {color:#8495a4;}
QLabel#muted {color:#a8bacb; font-size:9pt;}
QLabel#state {color:#77e6d0; font-weight:600;}
QPushButton,QComboBox,QLineEdit,QAbstractSpinBox {
  background:#203346; border:1px solid #345066; border-radius:6px; padding:6px 9px;}
QPushButton:hover {background:#2c465c;}
QPushButton#primary {background:#61dfc4;color:#072f31;border:none;font-weight:700;padding:10px 16px;}
QPushButton#primary:hover {background:#8cefd9;}
QPushButton:disabled {color:#70889b;}
QPlainTextEdit {background:#0b1520;border:1px solid #283d50;border-radius:8px;
 padding:9px;color:#c1d7e7;font:9pt 'Noto Sans Mono';}
QTabWidget::pane {border:1px solid #304458;border-radius:6px;}
QTabBar::tab {background:#172635;padding:9px 12px;}
QTabBar::tab:selected {background:#254250;color:#86f4d9;}
QComboBox QAbstractItemView,QMenu {background:#203346;color:white;}
QMenu::item {padding:7px 18px;}
QMenu::item:selected {background:#254250;color:#86f4d9;}
QMenu::item:disabled {color:#8495a4;}
QToolTip {background:#203346;color:white;border:1px solid #587186;padding:6px;}
QLabel#helpIcon {color:#acd3e7;border:1px solid #688ca3;border-radius:9px;font-size:9pt;font-weight:600;}
QLabel#helpIcon:hover {color:#081621;background:#86f4d9;border-color:#86f4d9;}
"""


AMOLED = STYLE + """
QDialog,QMainWindow,QPlainTextEdit,QTabWidget::pane {background:#000000;}
QPlainTextEdit {color:#e2e2e2;border-color:#333333;}
QPushButton,QComboBox,QLineEdit,QAbstractSpinBox,QComboBox QAbstractItemView,
QMenu,QToolTip {background:#111111;border-color:#393939;color:#eeeeee;}
QPushButton:hover {background:#222222;}
QPushButton:disabled,QAbstractSpinBox:disabled {color:#858585;background:#070707;}
QCheckBox::indicator {width:15px;height:15px;border:1px solid #777777;border-radius:4px;background:#090909;}
QCheckBox::indicator:checked {background:#61dfc4;border:1px solid #61dfc4;}
QTabBar::tab {background:#090909;color:#cccccc;}
QTabBar::tab:selected {background:#17211f;color:#86f4d9;}
QLabel#muted {color:#b3b3b3;}
QLabel#helpIcon {color:#d0d0d0;border-color:#888888;}
"""


WHITE = STYLE + """
QWidget {color:#1c3242; selection-background-color:#c6eae5; selection-color:#143134;}
QDialog,QMainWindow,QTabWidget::pane {background:#ffffff;}
QLabel#count,QLabel#state {color:#006c60;}
QLabel#muted {color:#506577;}
QLabel#helpIcon {color:#00685e;border-color:#659891;}
QLabel#helpIcon:hover {background:#00766b;color:white;border-color:#00766b;}
QLabel:disabled,QAbstractSpinBox:disabled,QPushButton:disabled,QComboBox:disabled {color:#697887;}
QPushButton,QComboBox,QLineEdit,QAbstractSpinBox,QComboBox QAbstractItemView,
QPlainTextEdit,QMenu,QToolTip {background:#ffffff; color:#1c3242; border-color:#b8c8d2;}
QPlainTextEdit {background:#f6f9fb;}
QPushButton:hover {background:#eaf2f6;}
QPushButton#primary {background:#00766b;color:#ffffff;}
QPushButton#primary:hover {background:#00665d;}
QPushButton:disabled,QAbstractSpinBox:disabled,QComboBox:disabled {background:#edf2f5;}
QTabBar::tab {background:#eef3f6;color:#385063;}
QTabBar::tab:selected,QMenu::item:selected {background:#d4f2ed;color:#00584f;}
QMenu::item:disabled {color:#798896;}
QCheckBox::indicator {width:15px;height:15px;border:1px solid #8195a1;border-radius:4px;background:white;}
QCheckBox::indicator:checked {background:#00766b;border-color:#00584f;}
QCheckBox::indicator:disabled {border-color:#c7d2db;background:#edf2f5;}
"""

THEMES = {"blue": STYLE, "amoled": AMOLED, "white": WHITE}


def apply_theme(theme):
    W.QApplication.instance().setStyleSheet(THEMES[theme])


def tip(key):
    # Quebras explícitas mantêm a dica curta mesmo em monitores largos.
    return "\n".join(textwrap.wrap(help_text(key), width=48, break_long_words=False))


class HelpIcon(W.QLabel):
    def __init__(self, key):
        super().__init__("?")
        self.key = key
        self.setObjectName("helpIcon")
        self.setAlignment(C.Qt.AlignmentFlag.AlignCenter)
        self.setFixedSize(18, 18)
        self.setCursor(C.Qt.CursorShape.WhatsThisCursor)
        self.setToolTipDuration(15000)
        self.translate()

    def translate(self):
        self.setToolTip(tip(self.key))
        self.setAccessibleName(tr("Ajuda"))
        self.setAccessibleDescription(help_text(self.key))


class HelpLabel(W.QWidget):
    """Mantém a ajuda ativa mesmo quando o campo está desativado."""
    def __init__(self, text, key):
        super().__init__()
        layout = W.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.caption = W.QLabel(text)
        layout.addWidget(self.caption)
        layout.addWidget(HelpIcon(key))
        layout.addStretch()


def help_row(control, key):
    row = W.QHBoxLayout()
    row.setSpacing(6)
    row.addWidget(control)
    row.addWidget(HelpIcon(key))
    row.addStretch()
    return row


def validate_region(region):
    if (isinstance(region, (list, tuple)) and len(region) == 4
            and all(type(n) in (int, float) and 0 <= n <= 1 for n in region)):
        x, y, width, height = region
        if width > 0 and height > 0 and x + width <= 1.0000001 and y + height <= 1.0000001:
            return
    raise ValueError(tr("A região deve caber na tela. Use frações de 0 a 1."))


def validate_presets(presets):
    if not isinstance(presets, dict):
        raise ValueError(tr("Perfil inválido."))
    names = {label.casefold() for label in OPTIONS["rod"].values()} | {"general", "merlin"}
    for key, preset in presets.items():
        name = key.removeprefix("custom:")
        if (not key.startswith("custom:") or not name.strip() or len(name) > 40
                or name != name.strip() or not name.isprintable()):
            raise ValueError(tr("Digite um nome para o perfil."))
        if name.casefold() in names:
            raise ValueError(tr("Já existe um perfil com esse nome."))
        names.add(name.casefold())
        optional = {"reel_region", "shapes", "fish_rgb", "fish_tol", "own_physics", "physics"}
        if (not isinstance(preset, dict) or set(preset) - optional != {"rgb", "end", "tol"}
                or type(preset.get("shapes", False)) is not bool
                or type(preset.get("own_physics", False)) is not bool
                or ("physics" in preset and not fisica.valid(preset["physics"]))
                or ("fish_rgb" in preset) != ("fish_tol" in preset)):
            raise ValueError(tr("Perfil inválido."))
        if "reel_region" in preset:
            validate_region(preset["reel_region"])
        colors = [preset["rgb"]]
        if "fish_rgb" in preset:
            colors.append(preset["fish_rgb"])
        if preset["end"] is not None:
            colors.append(preset["end"])
        for color in colors:
            if (not isinstance(color, list) or len(color) != 3
                    or not all(type(c) is int and 0 <= c <= 255 for c in color)):
                raise ValueError(tr("Cor inválida. Use #RRGGBB."))
        if any(type(v) is not int or not 0 <= v <= 255
               for v in (preset["tol"], preset.get("fish_tol", 0))):
            raise ValueError(tr("A tolerância deve ficar entre 0 e 255."))


def validate(cfg, defaults):
    validate_presets(cfg["presets"])
    hotbar.validate(cfg["hotbar"])
    hotbar.validate_profiles(cfg["hotbar_presets"], cfg["hotbar_profile"])
    for key, default in defaults.items():
        value = cfg[key]
        if key == "physics":
            if value != {} and not fisica.valid(value):
                raise ValueError(tr("Física inválida."))
            continue
        if key in ("presets", "hotbar", "hotbar_presets", "hotbar_profile"):
            continue
        if key == "rod" and value in cfg["presets"]:
            continue
        if key in OPTIONS:
            if value not in OPTIONS[key]:
                raise ValueError(tr("Modo inválido."))
        elif key.startswith("key_"):
            if value not in evdev.ecodes.ecodes or not value.startswith("KEY_"):
                raise ValueError(tr("Atalho inválido. Use nomes como KEY_F8."))
        elif isinstance(default, tuple):
            if not isinstance(value, (list, tuple)) or len(value) != len(default):
                raise ValueError(tr("Informe {} valores para {}.").format(len(default), key))
            if key.endswith("_region"):
                validate_region(value)
            elif any(type(item) is not int for item in value):
                raise ValueError(tr("Informe coordenadas ou cores inteiras."))
            elif key.endswith("_rgb") and not all(0 <= item <= 255 for item in value):
                raise ValueError(tr("Os canais de cor vão de 0 a 255."))
        elif isinstance(default, bool):
            if type(value) is not bool:
                raise ValueError(tr("Opção inválida."))
        elif key == "cycle_limit" and type(value) is not int:
            raise ValueError(tr("Informe um número inteiro de ciclos."))
        elif not (0 <= value <= maximum(key)) or value < minimum(key):
            raise ValueError(tr("Valor inválido para {}.").format(key))
    if cfg["nav_key_once"] and cfg["key_navigation"] in (cfg["key_toggle"], cfg["key_quit"]):
        raise ValueError(tr("Escolha outra tecla de navegação. Este atalho já controla o macro."))
    if cfg["key_toggle"] == cfg["key_quit"]:
        raise ValueError(tr("Escolha atalhos diferentes."))
    if cfg["cast_hold_max"] < cfg["cast_hold"]:
        raise ValueError(tr("O limite do lançamento deve cobrir o tempo de reserva."))
    if cfg["reel_end_grace"] >= cfg["reel_timeout"]:
        raise ValueError(tr("O limite do minigame deve superar a espera sem barra."))


def minimum(key):
    if key in {"cycle_limit", "max_fails", "shake_presses", "cast_min_px", "bar_min_col_px",
               "fish_min_col_px", "bar_min_width"}:
        return 1
    if key in {"cast_target", "cast_hold", "cast_hold_max", "shake_timeout",
               "vel_window", "reel_end_grace", "reel_timeout", "shake_interval"}:
        return .001
    return 0


def maximum(key):
    if key in {"cast_target", "deadband_frac"}:
        return 1
    if key in {"bar_min_value", "bar_max_spread", "fish_tol", "cast_tol"}:
        return 255
    return 999999


def load_settings(engine):
    if not engine.SETTINGS.is_file():
        return
    try:
        saved = json.loads(engine.SETTINGS.read_text())
        if "theme" not in saved and saved.get("amoled") is True:
            saved["theme"] = "amoled"
        values = {key: saved.get(key, default) for key, default in engine.DEFAULTS.items()}
        # Versões anteriores salvavam {} enquanto não havia medição global.
        if saved.get("physics", {}) == {}:
            values["physics"] = engine.DEFAULTS["physics"].copy()
        validate(values, engine.DEFAULTS)
        engine.CFG.update(values)
        set_language(values["language"])
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        engine.settings_error = tr("Usei os padrões. Erro ao ler ajustes: {}").format(exc)


def save_settings(engine, values):
    validate(values, engine.DEFAULTS)
    engine.write_settings(values)
    engine.CFG.update(values)


def open_screenshot(parent, engine):
    from PIL import Image
    filename, _ = W.QFileDialog.getOpenFileName(
        parent, tr("Abrir captura"), str(Path.home()), tr("Imagens (*.png *.jpg *.jpeg *.webp)"))
    if not filename:
        return None
    try:
        with Image.open(filename) as image:
            return engine.np.asarray(image.convert("RGB"))
    except (OSError, ValueError) as exc:
        W.QMessageBox.warning(parent, tr("Captura"), str(exc))
        return None


class Selection(W.QDialog):
    def __init__(self, parent, rgb, title):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowFlag(C.Qt.WindowType.WindowStaysOnTopHint)
        self.result_area = None
        self.rgb = rgb.copy(order="C")
        h, w = rgb.shape[:2]
        image = G.QImage(self.rgb.data, w, h, 3*w, G.QImage.Format.Format_RGB888)
        size = parent.screen().availableGeometry().size() * .86
        self.picture = W.QLabel()
        pixmap = G.QPixmap.fromImage(image).scaled(size, C.Qt.AspectRatioMode.KeepAspectRatio)
        self.picture.setPixmap(pixmap)
        self.picture.setFixedSize(pixmap.size())
        self.picture.setCursor(C.Qt.CursorShape.CrossCursor)
        self.band = W.QRubberBand(W.QRubberBand.Shape.Rectangle, self.picture)
        self.origin = None
        self.picture.installEventFilter(self)
        layout = W.QVBoxLayout(self)
        layout.addWidget(W.QLabel(title + "   •   " + tr("Arraste para selecionar. Esc cancela.")))
        layout.addWidget(self.picture)

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == C.QEvent.Type.MouseButtonPress:
            self.origin = event.position().toPoint()
            self.band.setGeometry(C.QRect(self.origin, C.QSize()))
            self.band.show()
        elif self.origin is not None and kind in (C.QEvent.Type.MouseMove, C.QEvent.Type.MouseButtonRelease):
            box = C.QRect(self.origin, event.position().toPoint()).normalized().intersected(obj.rect())
            self.band.setGeometry(box)
            if kind == C.QEvent.Type.MouseButtonRelease:
                self.origin = None
                if box.width() >= 3 and box.height() >= 4:
                    self.result_area = [round(n / total, 7) for n, total in (
                        (box.x(), obj.width()), (box.y(), obj.height()),
                        (box.width(), obj.width()), (box.height(), obj.height()))]
                    self.accept()
        return False


class Settings(W.QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.engine = parent.engine
        self.setWindowTitle(tr("Ajustes do Fisch"))
        self.resize(620, 595)
        root = W.QVBoxLayout(self)
        tabs = W.QTabWidget()
        root.addWidget(tabs)
        self.fields = {}
        for title, keys in GROUPS.items():
            page = W.QWidget()
            form = W.QFormLayout(page)
            form.setContentsMargins(16, 15, 16, 12)
            form.setFieldGrowthPolicy(W.QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
            tabs.addTab(page, tr(title))
            for key, label in keys.items():
                default = self.engine.DEFAULTS[key]
                if key in OPTIONS:
                    field = W.QComboBox()
                    for option, display in OPTIONS[key].items():
                        field.addItem(tr(display), option)
                elif isinstance(default, bool):
                    field = W.QCheckBox()
                elif isinstance(default, (tuple, str)):
                    field = W.QLineEdit()
                else:
                    if isinstance(default, int):
                        field = W.QSpinBox()
                    else:
                        field = W.QDoubleSpinBox()
                        field.setDecimals(4)
                        field.setSingleStep(.005)
                    field.setRange(math.ceil(minimum(key)) if isinstance(default, int) else minimum(key), maximum(key))
                    field.setButtonSymbols(W.QAbstractSpinBox.ButtonSymbols.NoButtons)
                caption = HelpLabel(tr(label), key)
                caption.caption.setBuddy(field)
                field.setAccessibleName(tr(label))
                field.setToolTip(tip(key))
                form.addRow(caption, field)
                self.fields[key] = field
            if title in ("Lançamento", "Visão"):
                target = "cast_region" if title == "Lançamento" else "reel_region"
                button = W.QPushButton(tr("Marcar em uma imagem…"))
                button.clicked.connect(lambda _, k=target: self.pick(k))
                form.addRow(help_row(button, "mark_cast" if target == "cast_region" else "mark_reel"))
                note = W.QLabel(tr("Use frações com ponto decimal, separadas por vírgulas.") + " " +
                    (tr("Marque o interior da barra vertical inteira, do verde até a base. "
                     "Para o modo Cor, marque só o alvo.") if target == "cast_region" else
                     tr("Marque a faixa horizontal inteira, incluindo ambas as extremidades.")))
                note.setWordWrap(True)
                note.setObjectName("muted")
                form.addRow(note)
            if title == "HUD":
                theme = self.fields["theme"]
                theme.currentIndexChanged.connect(lambda: apply_theme(theme.currentData()))
            if title == "Controle":
                def set_precision(active):
                    for key in ("lead", "deadband_px", "deadband_frac", "vel_window"):
                        field = self.fields[key]
                        field.setEnabled(not active)
                        field.parentWidget().layout().labelForField(field).caption.setEnabled(not active)
                def enable_mpc():
                    self.fields["predictive"].setEnabled(
                        self.fields["precision"].isChecked() and self.fields["use_physics"].isChecked())
                self.fields["precision"].toggled.connect(enable_mpc)
                self.fields["use_physics"].toggled.connect(enable_mpc)
                enable_mpc()
                self.fields["precision"].toggled.connect(set_precision)
                note = W.QLabel(tr("Precisão máxima estima as duas velocidades e ajusta a margem "
                                "à largura da barra. Os campos desativados valem só no modo padrão."))
                note.setWordWrap(True)
                note.setObjectName("muted")
                form.addRow(note)
            if title == "Ciclo":
                total = W.QLabel()
                total.setObjectName("muted")
                def update_wait():
                    delay = sum(self.fields[k].value() for k in ("reel_end_grace", "after_catch_wait"))
                    total.setText(tr("Espera total após a barra sumir ≈ {} s").format(
                        f"{delay:.3f}" if self.engine.CFG["language"] == "en_US" else f"{delay:.3f}".replace(".", ",")))
                for k in ("reel_end_grace", "after_catch_wait"):
                    self.fields[k].valueChanged.connect(update_wait)
                form.addRow(total)
                form.addRow(W.QLabel(tr("Use nomes como KEY_F8 e KEY_F10. Evite F9 no Roblox.")))
        self.update_row = W.QHBoxLayout()
        self.update_status = W.QLabel("Fisch " + atualizacao.VERSION)
        self.update_status.setWordWrap(True)
        self.update_button = W.QPushButton(tr("Verificar atualização"))
        self.update_button.clicked.connect(self.update_action)
        self.update_row.addWidget(self.update_status, 1)
        self.update_row.addWidget(self.update_button)
        root.addLayout(self.update_row)
        self.release = None
        self.update_poll = C.QTimer(self)
        self.update_poll.timeout.connect(self.update_result)
        if parent.pending_update:
            self.ready_to_restart()
        actions = W.QDialogButtonBox()
        actions.addButton(tr("Restaurar padrões"), W.QDialogButtonBox.ButtonRole.ResetRole).clicked.connect(
            lambda: self.populate(self.engine.DEFAULTS))
        actions.addButton(tr("Cancelar"), W.QDialogButtonBox.ButtonRole.RejectRole).clicked.connect(self.reject)
        actions.addButton(tr("Salvar"), W.QDialogButtonBox.ButtonRole.AcceptRole).clicked.connect(self.save)
        root.addWidget(actions)
        toggle = self.fields["nav_key_once"]
        navigation = self.fields["key_navigation"]
        toggle.toggled.connect(navigation.setEnabled)
        self.populate(self.engine.CFG)
        navigation.setEnabled(toggle.isChecked())
        self.rejected.connect(lambda: apply_theme(self.engine.CFG["theme"]))

    def ready_to_restart(self):
        self.update_status.setText(tr("Atualização verificada. Reinicie para concluir."))
        self.update_button.setText(tr("Reiniciar agora"))

    def update_action(self):
        window = self.parent()
        if window.busy or window.closing or window.updating:
            return
        if window.pending_update:
            window.restart_requested = True
            self.reject()
            C.QTimer.singleShot(0, window.close)
            return
        release = self.release
        root = self.engine.SETTINGS.resolve().parent
        result = self.update_queue = queue.SimpleQueue()

        def run():
            try:
                result.put(atualizacao.download(root, release) if release else atualizacao.check())
            except Exception as exc:
                result.put(exc)

        self.update_status.setText(tr("Baixando e verificando…") if release else tr("Consultando GitHub…"))
        window.updating = True
        self.setEnabled(False)
        self.update_poll.start(80)
        threading.Thread(target=run, daemon=True).start()

    def update_result(self):
        try:
            result = self.update_queue.get_nowait()
        except queue.Empty:
            return
        self.update_poll.stop()
        self.parent().updating = False
        self.setEnabled(True)
        if isinstance(result, Exception):
            self.update_status.setText(tr("Falha na atualização. Tente novamente."))
            self.update_status.setToolTip(str(result))
            self.update_button.setText(tr("Verificar atualização"))
            self.release = None
        elif self.release:
            self.parent().pending_update = result
            self.ready_to_restart()
        elif result:
            self.release = result
            self.update_status.setText(tr("Versão disponível • {}").format(result[0]))
            self.update_button.setText(tr("Atualizar"))
        else:
            self.update_status.setText(tr("Fisch {} está atualizado.").format(atualizacao.VERSION))

    def reject(self):
        if not self.parent().updating:
            super().reject()

    def populate(self, values):
        self.physics = values["physics"].copy()
        for key, field in self.fields.items():
            value = values[key]
            if key in OPTIONS:
                field.setCurrentIndex(field.findData(value))
            elif isinstance(field, W.QCheckBox):
                field.setChecked(value)
            elif isinstance(field, W.QLineEdit):
                field.setText(value if isinstance(value, str) else ", ".join(map(str, value)))
            else:
                field.setValue(value)

    def pick(self, key):
        rgb = open_screenshot(self, self.engine)
        if rgb is None:
            return
        picker = Selection(self, rgb, tr("Marque a barra de lançamento") if key == "cast_region" else tr("Marque a área de pesca"))
        if picker.exec():
            self.fields[key].setText(", ".join(map(str, picker.result_area)))
            if key == "cast_region" and self.fields["cast_mode"].currentData() != "color":
                self.fields["cast_mode"].setCurrentIndex(1)

    def save(self):
        values = dict(self.engine.CFG, physics=self.physics.copy())
        try:
            for key, field in self.fields.items():
                if key in OPTIONS:
                    value = field.currentData()
                elif isinstance(field, W.QCheckBox):
                    value = field.isChecked()
                elif isinstance(field, W.QLineEdit):
                    value = field.text().strip().upper()
                    if not key.startswith("key_"):
                        convert = float if key.endswith("_region") else int
                        value = list(map(convert, value.split(",")))
                else:
                    value = field.value()
                values[key] = value
            save_settings(self.engine, values)
            set_language(values["language"])
            self.parent().refresh_text()
            self.accept()
        except (ValueError, OSError, TypeError) as exc:
            W.QMessageBox.warning(self, tr("Confira os ajustes"), str(exc))


class ColorField(W.QWidget):
    def __init__(self, rgb, title="Cor da barra"):
        super().__init__()
        self.title = title
        row = W.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.text = W.QLineEdit(G.QColor(*rgb).name().upper())
        self.text.setMaxLength(7)
        self.text.setPlaceholderText("#RRGGBB")
        self.pick = W.QPushButton(tr("Escolher…"))
        self.pick.clicked.connect(self.choose)
        row.addWidget(self.text)
        row.addWidget(self.pick)
        self.text.textChanged.connect(self.preview)
        self.preview()

    def color(self):
        code = self.text.text().strip().removeprefix("#")
        color = G.QColor("#" + code)
        if len(code) != 6 or not color.isValid():
            raise ValueError(tr("Cor inválida. Use #RRGGBB."))
        return color

    def preview(self):
        try:
            color = self.color()
        except ValueError:
            self.pick.setStyleSheet("")
            return
        ink = "#000000" if G.qGray(color.rgb()) > 140 else "#ffffff"
        self.pick.setStyleSheet(f"background-color: {color.name()}; color: {ink};")

    def choose(self):
        try:
            initial = self.color()
        except ValueError:
            initial = G.QColor("white")
        chosen = W.QColorDialog.getColor(initial, self, tr("Cor da barra"))
        if chosen.isValid():
            self.text.setText(chosen.name().upper())

    def rgb(self):
        return list(self.color().getRgb()[:3])


class SkinPreview(W.QDialog):
    """Sobrepõe as leituras sem alterar a imagem usada para amostrar cores."""
    def __init__(self, editor, image):
        super().__init__(editor)
        self.editor = editor
        self.engine = editor.parent().engine
        self.setWindowTitle(tr("Testar imagem"))
        h, w = image.shape[:2]
        if h >= 540 or w < 2.7*h:
            area = self.engine.preset_region(editor.values())
            image = self.engine.crop_region(image, area)
        self.rgb = image.copy(order="C")
        h, w = self.rgb.shape[:2]
        if w < 2 or h < 2:
            raise ValueError(tr("A região deve caber na tela. Use frações de 0 a 1."))
        source = G.QImage(self.rgb.data, w, h, 3*w, G.QImage.Format.Format_RGB888)
        size = self.screen().availableGeometry().size() * .8
        self.base = G.QPixmap.fromImage(source).scaled(
            size.width(), max(80, size.height()-160), C.Qt.AspectRatioMode.KeepAspectRatio)
        self.picture = W.QLabel()
        self.picture.setFixedSize(self.base.size())
        self.picture.setCursor(C.Qt.CursorShape.CrossCursor)
        self.picture.installEventFilter(self)
        self.status = W.QLabel()
        self.status.setWordWrap(True)
        layout = W.QVBoxLayout(self)
        layout.addWidget(self.status)
        layout.addWidget(self.picture, alignment=C.Qt.AlignmentFlag.AlignCenter)
        row = W.QHBoxLayout()
        row.addWidget(W.QLabel(tr("Clique na imagem para escolher")))
        self.target = W.QComboBox()
        self.target.addItems([tr("Cor da barra"), tr("Cor final"), tr("Cor do marcador")])
        row.addWidget(self.target, 1)
        close = W.QPushButton(tr("Voltar"))
        close.clicked.connect(self.accept)
        row.addWidget(close)
        layout.addLayout(row)
        self.redraw()

    def redraw(self):
        self.result = self.engine.detect_preset(self.rgb, self.editor.values())
        pixmap = self.base.copy()
        if self.result:
            self.status.setText(tr("Verde marca os limites da barra. Rosa marca o peixe."))
            painter = G.QPainter(pixmap)
            for key, color in (("bar_l", "#50ffa0"), ("bar_r", "#50ffa0"), ("fish_x", "#ff449e")):
                x = round((self.result[key]+.5)*pixmap.width()/self.rgb.shape[1])
                for ink, width in (("#101018", 4), (color, 2)):
                    painter.setPen(G.QPen(G.QColor(ink), width))
                    painter.drawLine(x, 0, x, pixmap.height())
            painter.end()
        else:
            self.status.setText(tr("Par não encontrado. Confira a área, as cores e a tolerância."))
        self.picture.setPixmap(pixmap)

    def eventFilter(self, obj, event):
        if obj is self.picture and event.type() == C.QEvent.Type.MouseButtonPress:
            h, w = self.rgb.shape[:2]
            x = int(event.position().x()*w/obj.width())
            y = int(event.position().y()*h/obj.height())
            if 0 <= x < w and 0 <= y < h:
                index = self.target.currentIndex()
                editor = self.editor
                if index == 1:
                    editor.gradient.setChecked(True)
                if index == 2:
                    editor.custom_marker.setChecked(True)
                field = (editor.start, editor.end, editor.marker)[index]
                field.text.setText(G.QColor(*self.rgb[y, x].tolist()).name().upper())
                self.redraw()
            return True
        return False


class PresetEditor(W.QDialog):
    def __init__(self, parent, key=None):
        super().__init__(parent)
        self.key = key
        preset = parent.engine.CFG["presets"].get(key, {
            "rgb": [241, 241, 241], "end": None, "tol": 20})
        self.setWindowTitle(tr("Editar perfil") if key else tr("Novo perfil"))
        self.setMinimumWidth(485)
        form = W.QFormLayout(self)
        self.name = W.QLineEdit(key.removeprefix("custom:") if key else "")
        self.name.setMaxLength(40)
        self.start = ColorField(preset["rgb"])
        self.gradient = W.QCheckBox(tr("A cor muda durante a pesca"))
        self.gradient.setChecked(preset["end"] is not None)
        self.end = ColorField(preset["end"] or preset["rgb"], "Cor final")
        self.end.setEnabled(self.gradient.isChecked())
        self.gradient.toggled.connect(self.end.setEnabled)
        self.tol = W.QSpinBox()
        self.tol.setRange(0, 255)
        self.tol.setPrefix("± ")
        self.tol.setValue(preset["tol"])
        form.addRow(HelpLabel(tr("Nome"), "preset_name"), self.name)
        self.shapes = W.QCheckBox(tr("Reconhecer skins pelos contornos"))
        self.shapes.setChecked(preset.get("shapes", key is None))
        form.addRow(help_row(self.shapes, "skin_shapes"))
        form.addRow(HelpLabel(tr("Cor da barra"), "preset_color"), self.start)
        form.addRow(help_row(self.gradient, "gradient"))
        form.addRow(HelpLabel(tr("Cor final"), "end_color"), self.end)
        form.addRow(HelpLabel(tr("Tolerância RGB"), "preset_tol"), self.tol)
        self.custom_marker = W.QCheckBox(tr("Personalizar a cor do marcador"))
        self.custom_marker.setChecked("fish_rgb" in preset)
        self.marker = ColorField(preset.get("fish_rgb", parent.engine.CFG["fish_rgb"]), "Cor do marcador")
        self.marker_tol = W.QSpinBox()
        self.marker_tol.setRange(0, 255)
        self.marker_tol.setPrefix("± ")
        self.marker_tol.setValue(preset.get("fish_tol", parent.engine.CFG["fish_tol"]))
        for field in (self.marker, self.marker_tol):
            field.setEnabled(self.custom_marker.isChecked())
            self.custom_marker.toggled.connect(field.setEnabled)
        form.addRow(help_row(self.custom_marker, "skin_marker"))
        form.addRow(HelpLabel(tr("Cor do marcador"), "skin_marker"), self.marker)
        form.addRow(HelpLabel(tr("Tolerância do marcador"), "skin_tol"), self.marker_tol)
        hint = W.QLabel(tr("Com contornos ativados, as cores são usadas como alternativa. "
                           "Desative os contornos para exigir as cores escolhidas."))
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        form.addRow(hint)
        self.area_info = W.QLabel()
        self.area_info.setObjectName("muted")
        self.area_info.setWordWrap(True)
        form.addRow(HelpLabel(tr("Área da pesca"), "preset_region"), self.area_info)
        area_actions = W.QHBoxLayout()
        self.capture_button = W.QPushButton(tr("Calibrar pesca"))
        self.image_button = W.QPushButton(tr("Abrir captura"))
        self.reset_area = W.QPushButton(tr("Usar padrão"))
        for button in (self.capture_button, self.image_button, self.reset_area):
            button.setAutoDefault(False)
            area_actions.addWidget(button)
        form.addRow(area_actions)
        self.model = preset.get("physics")
        self.own = W.QCheckBox(tr("Usar física própria neste perfil"))
        self.own.setChecked(preset.get("own_physics", False))
        self.own.setToolTip(tip("own_physics"))
        form.addRow(help_row(self.own, "own_physics"))
        self.test_button = W.QPushButton(tr("Testar imagem"))
        self.test_button.setAutoDefault(False)
        self.test_button.clicked.connect(self.test_image)
        form.addRow(help_row(self.test_button, "skin_test"))
        self.capture_timer = C.QTimer(self)
        self.capture_timer.setSingleShot(True)
        self.capture_timer.timeout.connect(self.capture_area)
        self.finished.connect(self.cancel_capture)
        self.capture_button.clicked.connect(self.arm_capture)
        self.image_button.clicked.connect(self.pick_area)
        self.reset_area.clicked.connect(lambda: self.set_area(None))
        self.set_area(preset.get("reel_region"))
        buttons = W.QDialogButtonBox()
        buttons.addButton(tr("Cancelar"), W.QDialogButtonBox.ButtonRole.RejectRole).clicked.connect(self.reject)
        buttons.addButton(tr("Salvar"), W.QDialogButtonBox.ButtonRole.AcceptRole).clicked.connect(self.save)
        self.measure = buttons.addButton(tr("Salvar e calibrar física…"), W.QDialogButtonBox.ButtonRole.ActionRole)
        self.measure.setAutoDefault(False)
        self.measure.clicked.connect(lambda: self.save(calibrate=True))
        form.addRow(buttons)

    def values(self):
        preset = {"rgb": self.start.rgb(), "tol": self.tol.value(),
                  "end": self.end.rgb() if self.gradient.isChecked() else None}
        if self.model:
            preset["physics"] = self.model
        if self.own.isChecked():
            preset["own_physics"] = True
        if self.area is not None:
            preset["reel_region"] = self.area
        if self.shapes.isChecked():
            preset["shapes"] = True
        if self.custom_marker.isChecked():
            preset.update(fish_rgb=self.marker.rgb(), fish_tol=self.marker_tol.value())
        return preset

    def test_image(self):
        image = open_screenshot(self, self.parent().engine)
        if image is not None:
            try:
                self.values()
                SkinPreview(self, image).exec()
            except ValueError as exc:
                W.QMessageBox.warning(self, tr("Confira os ajustes"), str(exc))

    def set_area(self, area):
        self.area = area
        self.reset_area.setEnabled(area is not None)
        if area is None:
            self.area_info.setText(tr("Padrão • usa a área definida em Visão."))
        else:
            self.area_info.setText(tr("Personalizada • posição {:.1%}, {:.1%} • tamanho {:.1%} × {:.1%}").format(*area))

    def select_area(self, image):
        picker = Selection(self, image, tr("Marque a faixa horizontal inteira, de ponta a ponta"))
        if not picker.exec():
            return
        area = picker.result_area
        if int(area[3] * image.shape[0]) < self.parent().engine.CFG["fish_min_col_px"]:
            W.QMessageBox.warning(self, tr("Confira os ajustes"),
                                 tr("A seleção está baixa demais. Inclua toda a altura da linha do peixe."))
            return
        self.set_area(area)

    def pick_area(self):
        image = open_screenshot(self, self.parent().engine)
        if image is not None:
            self.select_area(image)

    def arm_capture(self):
        window = self.parent()
        if window.catch_pending is self:
            self.cancel_capture()
            return
        if window.busy or window.catch_pending is not None:
            return
        self.use_shortcut = bool(window.devices)
        if self.use_shortcut:
            key = window.engine.CFG["key_toggle"].removeprefix("KEY_")
            message = tr("Volte ao jogo e pesque manualmente. Quando a barra horizontal aparecer, "
                         "pressione {} para capturar a tela. O macro continuará pausado.").format(key)
        else:
            message = tr("Sem atalho disponível. Volte ao jogo com a barra visível. "
                         "A captura será feita em 5 segundos.")
        if W.QMessageBox.question(self, tr("Calibrar pesca"), message) != W.QMessageBox.StandardButton.Yes:
            return
        window.catch_pending = self
        self.capture_button.setText(tr("Cancelar captura"))
        self.image_button.setEnabled(False)
        window.showMinimized()
        self.showMinimized()
        if not self.use_shortcut:
            self.capture_timer.start(5000)

    def cancel_capture(self):
        window = self.parent()
        if window.catch_pending is self:
            self.capture_timer.stop()
            window.catch_pending = None
            self.capture_button.setText(tr("Calibrar pesca"))
            self.image_button.setEnabled(True)
            if not window.closing:
                window.showNormal()

    def capture_area(self):
        window = self.parent()
        if window.catch_pending is not self or window.closing:
            return
        try:
            image = window.engine.Screen().grab_screen()
        except Exception as exc:
            self.cancel_capture()
            self.showNormal()
            W.QMessageBox.warning(self, tr("Captura"), tr("Falha na captura: {}").format(exc))
            return
        self.cancel_capture()
        self.showNormal()
        self.select_area(image)

    def save(self, checked=False, *, calibrate=False):
        window = self.parent()
        presets = window.engine.CFG["presets"].copy()
        if self.key is not None:
            del presets[self.key]
        key = "custom:" + self.name.text().strip()
        try:
            if key in presets:
                raise ValueError(tr("Já existe um perfil com esse nome."))
            presets[key] = self.values()
            current = window.engine.CFG["rod"]
            if calibrate:
                presets[key]["own_physics"] = True
            selected = key if calibrate or self.key is None or self.key == current else current
            window.save_presets(presets, selected)
        except (OSError, ValueError) as exc:
            W.QMessageBox.warning(self, tr("Confira os ajustes"), str(exc))
            return
        self.accept()
        if calibrate:
            C.QTimer.singleShot(0, window.physics_dialog)


class HotbarDialog(W.QDialog):
    """As alterações e os resets só passam a valer ao salvar."""
    def __init__(self, parent):
        super().__init__(parent)
        self.engine = parent.engine
        cfg = self.engine.CFG
        # O formulário produz dicionários novos. Cancelar descarta as alterações.
        self.lists = {"": cfg["hotbar"], **cfg["hotbar_presets"]}
        self.current = cfg["hotbar_profile"]
        self.setWindowTitle(tr("Itens da barra de atalhos"))
        self.resize(780, min(850, int(parent.screen().availableGeometry().height() * .90)))
        root = W.QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)
        profiles_row = W.QHBoxLayout()
        profiles_row.addWidget(HelpLabel(tr("Perfil de itens"), "hotbar_profile"))
        self.profile = W.QComboBox()
        self.profile.setSizeAdjustPolicy(W.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.profile.setMinimumContentsLength(10)
        profiles_row.addWidget(self.profile, 1)
        self.new_profile = W.QPushButton(tr("Salvar como…"))
        self.new_profile.setToolTip(tr("Nova cópia com contadores zerados"))
        self.rename_profile = W.QPushButton(tr("Renomear"))
        self.delete_profile = W.QPushButton(tr("Excluir"))
        for button in (self.new_profile, self.rename_profile, self.delete_profile):
            button.setAutoDefault(False)
            profiles_row.addWidget(button)
            if button is self.new_profile:
                profiles_row.addWidget(HelpIcon("copy_profile"))
        self.new_profile.clicked.connect(lambda: self.name_profile(False))
        self.rename_profile.clicked.connect(lambda: self.name_profile(True))
        self.delete_profile.clicked.connect(self.remove_profile)
        self.profile.currentIndexChanged.connect(self.switch_profile)
        root.addLayout(profiles_row)
        hint = W.QLabel(tr("Salvar aplica as alterações e ativa a lista selecionada. Cada perfil tem contadores próprios."))
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        root.addWidget(hint)
        form = W.QFormLayout()
        self.rod = W.QComboBox()
        self.rod.addItems(list(hotbar.KEYS))
        form.addRow(HelpLabel(tr("Slot da vara"), "rod_slot"), self.rod)
        self.first = W.QComboBox()
        self.first.addItem(tr("Aguardar o intervalo de cada item"), False)
        self.first.addItem(tr("Usar todos os itens ativos ao iniciar"), True)
        form.addRow(HelpLabel(tr("Primeiro uso"), "first_use"), self.first)
        root.addLayout(form)
        note = W.QLabel(tr("Inicie com a vara equipada. O macro usa os itens entre pescas. "
                           "Os intervalos reiniciam a cada início do macro. Os contadores permanecem salvos."))
        note.setWordWrap(True)
        note.setObjectName("muted")
        root.addWidget(note)
        scroll = W.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(W.QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea, QWidget#slots {background: transparent;}")
        page = W.QWidget()
        page.setObjectName("slots")
        grid = W.QGridLayout(page)
        grid.setContentsMargins(0, 2, 4, 2)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(2)
        columns = (("Slot", "slot"), ("Ativo", "enabled"), ("Minutos", "minutes"),
                   ("Segundos", "seconds"), ("Limite", "item_limit"), ("Usos", "used"),
                   ("Zerar", "item_reset"))
        for col, (text, hint_key) in enumerate(columns):
            label = HelpLabel(tr(text), hint_key)
            grid.addWidget(label, 0, col, C.Qt.AlignmentFlag.AlignCenter)
        self.rows = {}
        for row, key in enumerate(hotbar.KEYS, 1):
            slot = W.QLabel()
            slot.setAlignment(C.Qt.AlignmentFlag.AlignCenter)
            active = W.QCheckBox()
            mins = self.number(0, 9999, 0)
            secs = self.number(0, 59, 0)
            limit = self.number(0, hotbar.MAX_LIMIT, 0)
            limit.setSpecialValueText(tr("Infinito"))
            used = W.QLabel()
            used.setAlignment(C.Qt.AlignmentFlag.AlignCenter)
            reset = W.QPushButton(tr("Zerar"))
            reset.setAutoDefault(False)
            reset.clicked.connect(lambda _, counter=used: counter.setText("0"))
            self.rows[key] = (slot, active, mins, secs, limit, used, reset)
            for col, widget in enumerate(self.rows[key]):
                grid.addWidget(widget, row, col)
                text, hint_key = columns[col]
                widget.setAccessibleName(f"Slot {key} • {tr(text)}")
                widget.setToolTip(tip(hint_key))
            grid.setAlignment(active, C.Qt.AlignmentFlag.AlignCenter)
            active.toggled.connect(self.update_rows)
        self.rod.currentTextChanged.connect(self.update_rows)
        scroll.setWidget(page)
        root.addWidget(scroll, 1)
        help_text = W.QLabel(tr("Limite 0 = infinito. Cada uso conta um clique enviado. "
                                "O jogo não confirma o consumo ao macro. Zerar só vale após salvar."))
        help_text.setObjectName("muted")
        help_text.setWordWrap(True)
        root.addWidget(help_text)
        timings = W.QHBoxLayout()
        self.equip = self.number(50, 10000, 50)
        self.after = self.number(50, 10000, 50)
        for title, spin in ((tr("Antes do clique"), self.equip), (tr("Após usar"), self.after)):
            spin.setSuffix(" ms")
            spin.setSingleStep(50)
            timings.addWidget(HelpLabel(title, "equip_ms" if spin is self.equip else "use_ms"))
            timings.addWidget(spin)
        root.addLayout(timings)
        buttons = W.QDialogButtonBox()
        buttons.addButton(tr("Cancelar"), W.QDialogButtonBox.ButtonRole.RejectRole).clicked.connect(self.reject)
        save = buttons.addButton(tr("Salvar"), W.QDialogButtonBox.ButtonRole.AcceptRole)
        save.setDefault(True)
        save.clicked.connect(self.save)
        root.addWidget(buttons)
        self.show_profile(self.current)

    @staticmethod
    def number(low, high, value):
        field = W.QSpinBox()
        field.setRange(low, high)
        field.setValue(value)
        field.setAlignment(C.Qt.AlignmentFlag.AlignCenter)
        field.setButtonSymbols(W.QAbstractSpinBox.ButtonSymbols.NoButtons)
        return field

    def update_rows(self):
        for key, (slot, active, mins, secs, limit, used, reset) in self.rows.items():
            reserved = key == self.rod.currentText()
            slot.setText(f"{key} • {tr('Vara')}" if reserved else key)
            if reserved:
                with C.QSignalBlocker(active):
                    active.setChecked(False)
            active.setEnabled(not reserved)
            for field in (mins, secs, limit):
                field.setEnabled(active.isChecked())

    def show_profile(self, name):
        self.current = name
        with C.QSignalBlocker(self.profile):
            self.profile.clear()
            for key in self.lists:
                self.profile.addItem(key or "Manual", key)
            self.profile.setCurrentIndex(self.profile.findData(name))
        self.rename_profile.setEnabled(bool(name))
        self.delete_profile.setEnabled(bool(name))
        config = self.lists[name]
        with C.QSignalBlocker(self.rod):
            self.rod.setCurrentText(config["rod"])
        self.first.setCurrentIndex(int(config["immediate"]))
        self.equip.setValue(config["equip_ms"])
        self.after.setValue(config["use_ms"])
        for key, (_, active, mins, secs, limit, used, _) in self.rows.items():
            item = config["slots"][key]
            with C.QSignalBlocker(active):
                active.setChecked(item["enabled"])
            minutes, seconds = divmod(item["interval"], 60)
            mins.setValue(minutes)
            secs.setValue(seconds)
            limit.setValue(item["limit"])
            used.setText(str(item["used"]))
        self.update_rows()

    def switch_profile(self):
        name = self.profile.currentData()
        try:
            self.lists[self.current] = self.read_form()
        except ValueError as exc:
            with C.QSignalBlocker(self.profile):
                self.profile.setCurrentIndex(self.profile.findData(self.current))
            W.QMessageBox.warning(self, tr("Confira os ajustes"), str(exc))
            return
        self.show_profile(name)

    def name_profile(self, rename):
        if rename and not self.current:
            return
        title = tr("Renomear") if rename else tr("Nova cópia com contadores zerados")
        name, ok = W.QInputDialog.getText(self, title, tr("Nome do perfil"),
                                          text=self.current if rename else "")
        if not ok:
            return
        name = name.strip()
        try:
            config = self.read_form()
            profiles = self.lists.copy()
            if rename:
                del profiles[self.current]
            else:
                for item in config["slots"].values():
                    item["used"] = 0
            if not name:
                raise ValueError(tr("Digite um nome para o perfil."))
            if name in profiles:
                raise ValueError(tr("Já existe um perfil com esse nome."))
            profiles[name] = config
            hotbar.validate_profiles({k: v for k, v in profiles.items() if k}, name)
        except ValueError as exc:
            W.QMessageBox.warning(self, tr("Confira os ajustes"), str(exc))
            return
        self.lists = profiles
        self.show_profile(name)

    def remove_profile(self):
        if not self.current:
            return
        question = tr("Excluir o perfil “{}”?").format(self.current)
        if W.QMessageBox.question(self, tr("Excluir perfil"), question,
                                  W.QMessageBox.StandardButton.Yes | W.QMessageBox.StandardButton.No,
                                  W.QMessageBox.StandardButton.No) == W.QMessageBox.StandardButton.Yes:
            del self.lists[self.current]
            self.show_profile("")

    def read_form(self):
        slots = {}
        for key, (_, active, mins, secs, limit, used, _) in self.rows.items():
            interval = mins.value() * 60 + secs.value()
            if not active.isChecked() and interval == 0:
                interval = 1
            slots[key] = dict(enabled=active.isChecked(), interval=interval,
                              limit=limit.value(), used=int(used.text()))
        config = dict(rod=self.rod.currentText(), immediate=self.first.currentData(),
                      equip_ms=self.equip.value(), use_ms=self.after.value(), slots=slots)
        hotbar.validate(config)
        return config

    def save(self):
        try:
            self.lists[self.current] = self.read_form()
            profiles = {k: v for k, v in self.lists.items() if k}
            save_settings(self.engine, dict(self.engine.CFG, hotbar=self.lists[""],
                                            hotbar_presets=profiles, hotbar_profile=self.current))
        except (OSError, ValueError, TypeError) as exc:
            W.QMessageBox.warning(self, tr("Confira os ajustes"), str(exc))
            return
        self.accept()


def physics_summary(model):
    if not model:
        return tr("Sem medição")
    return tr("Aceleração → {:.0f} / ← {:.0f} px/s² • atraso {:.0f} ms • R² {:.2f}").format(
        model["right"], model["left"], 1000*model["delay"], model["score"])


class PhysicsDialog(W.QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        cfg = parent.engine.CFG
        self.setWindowTitle(tr("Calibrar física"))
        self.setMinimumWidth(490)
        form = W.QFormLayout(self)
        form.setContentsMargins(18, 16, 18, 16)
        form.setVerticalSpacing(12)
        rod = cfg["rod"]
        preset = cfg["presets"].get(rod, {})
        self.target = W.QComboBox()
        self.target.addItem(tr("Padrão para todas as varas"), "default")
        if rod in cfg["presets"]:
            self.target.addItem(tr("Somente este perfil"), rod)
            if preset.get("own_physics"):
                self.target.setCurrentIndex(1)
        self.target.addItem(tr("Só comparar • não aplicar"), "compare")
        form.addRow(tr("Destino"), self.target)
        self.label = W.QLineEdit(parent.rod.currentText())
        self.label.setMaxLength(60)
        form.addRow(tr("Vara equipada"), self.label)

        def note(text):
            line = W.QLabel(text)
            line.setTextFormat(C.Qt.TextFormat.PlainText)
            line.setWordWrap(True)
            form.addRow(line)
        note(tr("Padrão") + " • " + physics_summary(cfg["physics"]))
        if preset:
            note(tr("Perfil") + " • " + physics_summary(preset.get("physics")))
        key = cfg["key_toggle"].removeprefix("KEY_")
        note(tr("Equipe a vara, volte ao jogo e deixe o cursor sobre a água. O macro lança, "
                "faz o shake e mede até 3 pescas. Não clique durante o teste. Pode perder peixes."))
        note(tr("Mantenha o jogo em foco. Para parar, pressione {} ou volte à janela do Fisch.").format(key)
             if parent.devices else tr("Mantenha o jogo em foco. Volte à janela do Fisch para parar."))
        note(tr("O teste usa Precisão máxima e salva recortes da barra. Uma medição válida substitui a física do destino escolhido."))
        buttons = W.QDialogButtonBox()
        buttons.addButton(tr("Cancelar"), W.QDialogButtonBox.ButtonRole.RejectRole).clicked.connect(self.reject)
        self.arm = buttons.addButton(tr("Aguardar {}").format(parent.physics_key), W.QDialogButtonBox.ButtonRole.ActionRole)
        self.arm.setEnabled(parent.physics_available)
        self.arm.clicked.connect(lambda: self.done(2))
        self.start = buttons.addButton(tr("Iniciar em 5 s"), W.QDialogButtonBox.ButtonRole.AcceptRole)
        self.start.setObjectName("primary")
        self.start.clicked.connect(self.accept)
        form.addRow(buttons)


class Window(W.QMainWindow):
    def __init__(self, engine):
        super().__init__()
        self.engine = engine
        set_language(engine.CFG["language"])
        self.messages = queue.SimpleQueue()
        engine.report = lambda kind, value: self.messages.put((kind, value))
        self.stop = threading.Event()
        self.navigate = threading.Event()
        self.busy = self.closing = False
        self.resume_pending = False
        self.updating = self.restart_requested = False
        self.pending_update = None
        self.catch_pending = None
        self.calibration = None
        self.armed = False
        self.cycles = 0
        self.active_seconds = 0.
        self.active_since = None
        self.displayed_second = -1
        self.session_cycles = 0
        self.devices = []
        self.last_toggle_event = None
        self.next_keys_check = 0.
        self.resize(615, 535)
        body = W.QWidget()
        self.setCentralWidget(body)
        root = W.QVBoxLayout(body)
        root.setContentsMargins(20, 17, 20, 18)
        root.setSpacing(11)
        heading = W.QHBoxLayout()
        title = W.QLabel("Fisch")
        title.setObjectName("title")
        heading.addWidget(title)
        heading.addStretch()
        self.state = W.QLabel()
        self.state.setObjectName("state")
        heading.addWidget(self.state)
        root.addLayout(heading)
        stats = W.QHBoxLayout()
        self.total, self.elapsed, self.rate = W.QLabel(), W.QLabel(), W.QLabel()
        self.cycles_label, self.elapsed_label, self.rate_label = W.QLabel(), W.QLabel(), W.QLabel()
        for value, caption in ((self.total, self.cycles_label),
                               (self.elapsed, self.elapsed_label),
                               (self.rate, self.rate_label)):
            column = W.QVBoxLayout()
            column.setSpacing(0)
            value.setObjectName("count")
            caption.setObjectName("muted")
            for label in (value, caption):
                label.setAlignment(C.Qt.AlignmentFlag.AlignCenter)
                column.addWidget(label)
            stats.addLayout(column, 1)
        root.addLayout(stats)
        row = W.QHBoxLayout()
        self.reset = W.QPushButton()
        self.reset.clicked.connect(self.clear_count)
        row.addWidget(self.reset)
        row.addWidget(HelpIcon("reset"))
        row.addStretch()
        self.limit_label = W.QLabel()
        self.limit = W.QSpinBox()
        self.limit.setRange(minimum("cycle_limit"), maximum("cycle_limit"))
        self.limit.setKeyboardTracking(False)
        self.limit.setValue(engine.CFG["cycle_limit"])
        self.limit_label.setBuddy(self.limit)
        self.infinite = W.QCheckBox()
        self.infinite.setChecked(engine.CFG["infinite"])
        self.limit.setEnabled(not self.infinite.isChecked())
        self.limit.valueChanged.connect(self.change_limit)
        self.infinite.toggled.connect(self.change_limit)
        row.addWidget(self.limit_label)
        row.addWidget(HelpIcon("cycle_limit"))
        row.addWidget(self.limit)
        row.addWidget(self.infinite)
        row.addWidget(HelpIcon("infinite"))
        root.addLayout(row)
        rod_row = W.QHBoxLayout()
        self.rod_label = W.QLabel()
        self.rod = W.QComboBox()
        self.rod_label.setBuddy(self.rod)
        self.rod.currentIndexChanged.connect(self.change_rod)
        rod_row.addWidget(self.rod_label)
        rod_row.addWidget(HelpIcon("rod"))
        rod_row.addWidget(self.rod, 1)
        self.rod.setSizeAdjustPolicy(W.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.rod.setMinimumContentsLength(10)
        self.presets_button = W.QPushButton()
        menu = W.QMenu(self.presets_button)
        self.add_preset = menu.addAction("")
        self.edit_preset = menu.addAction("")
        self.delete_preset = menu.addAction("")
        self.add_preset.triggered.connect(lambda: PresetEditor(self).exec())
        self.edit_preset.triggered.connect(lambda: self.edit_rod(self.rod.currentData()))
        self.delete_preset.triggered.connect(lambda: self.remove_preset())
        menu.addSeparator()
        self.custom_rods = menu.addMenu("")
        self.custom_rods.aboutToShow.connect(self.list_custom_rods)
        self.presets_button.setMenu(menu)
        rod_row.addWidget(self.presets_button)
        rod_row.addWidget(HelpIcon("presets"))
        self.items_button = W.QPushButton()
        self.items_button.clicked.connect(self.configure_items)
        rod_row.addWidget(self.items_button)
        rod_row.addWidget(HelpIcon("items"))
        root.addLayout(rod_row)
        physics_row = W.QHBoxLayout()
        self.physics_button = W.QPushButton()
        self.physics_button.clicked.connect(self.arm_physics)
        self.physics_options = W.QPushButton()
        self.physics_options.clicked.connect(self.physics_dialog)
        self.physics_info = W.QLabel()
        self.physics_info.setObjectName("muted")
        physics_row.addWidget(self.physics_button)
        physics_row.addWidget(self.physics_options)
        physics_row.addWidget(HelpIcon("physics"))
        physics_row.addWidget(self.physics_info, 1)
        root.addLayout(physics_row)
        self.log = W.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(300)
        root.addWidget(self.log)
        self.hint = W.QLabel()
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        root.addWidget(self.hint)
        actions = W.QHBoxLayout()
        self.start = W.QPushButton()
        self.start.setObjectName("primary")
        self.start.clicked.connect(lambda: self.toggle(True))
        self.options = W.QPushButton()
        self.options.clicked.connect(self.configure)
        self.calibrate = W.QPushButton()
        self.calibrate.clicked.connect(self.snapshot)
        for button in (self.start, self.options, self.calibrate):
            actions.addWidget(button)
        actions.addWidget(HelpIcon("calibrate"))
        root.addLayout(actions)
        self.physics_available = False
        self.refresh_text()
        self.write(tr("Equipe a vara e deixe o cursor sobre a água. Use o atalho no jogo."))
        if hasattr(engine, "settings_error"):
            self.write(engine.settings_error)
        self.refresh_keys()
        self.timer = C.QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(10)

    def refresh_text(self):
        self.setWindowTitle(tr("Fisch • Assistente de pesca"))
        self.log.setAccessibleName(tr("Registro de atividade"))
        self.state.setText(tr("Pausado"))
        self.cycles_label.setText(tr("ciclos concluídos"))
        self.elapsed_label.setText(tr("tempo ativo"))
        self.rate_label.setText(tr("média de ciclos/min"))
        for value, caption in ((self.total, self.cycles_label), (self.elapsed, self.elapsed_label),
                               (self.rate, self.rate_label)):
            value.setAccessibleName(caption.text())
            value.setToolTip(tip("stats"))
            caption.setToolTip(tip("stats"))
        self.refresh_stats(force=True)
        self.limit_label.setText(tr("Parar após"))
        self.infinite.setText(tr("Infinito"))
        for icon in self.centralWidget().findChildren(HelpIcon):
            icon.translate()
        self.limit.setToolTip(tip("cycle_limit"))
        self.infinite.setToolTip(tip("infinite"))
        self.reset.setToolTip(tip("reset"))
        self.calibrate.setToolTip(tip("calibrate"))
        self.rod_label.setText(tr("Vara de pesca"))
        self.presets_button.setText(tr("Perfis"))
        self.items_button.setText(tr("Itens"))
        self.items_button.setToolTip(tr("Itens da barra de atalhos"))
        self.custom_rods.setTitle(tr("Perfis de vara personalizados"))
        self.custom_rods.setEnabled(bool(self.engine.CFG["presets"]))
        self.add_preset.setText(tr("Novo perfil") + "…")
        self.edit_preset.setText(tr("Editar perfil") + "…")
        self.delete_preset.setText(tr("Excluir perfil") + "…")
        with C.QSignalBlocker(self.rod):
            self.rod.clear()
            for key, label in OPTIONS["rod"].items():
                self.rod.addItem(tr(label), key)
            for key in self.engine.CFG["presets"]:
                self.rod.addItem(key.removeprefix("custom:"), key)
            self.rod.setCurrentIndex(self.rod.findData(self.engine.CFG["rod"]))
        self.update_preset_actions()
        self.reset.setText(tr("Zerar"))
        self.start.setText(tr("Iniciar"))
        self.options.setText(tr("Ajustes"))
        self.calibrate.setText(tr("Calibrar lançamento"))
        self.physics_options.setText(tr("Opções de física…"))
        self.physics_caption()
        self.physics_button.setToolTip(tip("physics"))
        keys = [self.engine.CFG[k] for k in ("key_toggle", "key_quit")]
        self.hint.setText(f"{keys[0][4:]}  {tr('Iniciar / pausar')}     •     {keys[1][4:]}  {tr('Sair')}")

    def physics_status(self):
        cfg = self.engine.CFG
        preset = cfg["presets"].get(cfg["rod"], {})
        if not cfg["use_physics"]:
            status = tr("Física calibrada desativada")
        elif preset.get("own_physics"):
            status = tr("Física própria") if preset.get("physics") else tr("Perfil sem medição • usando padrão")
        else:
            status = tr("Física padrão") if cfg["physics"] else tr("Física original • sem medição")
        self.physics_info.setText(status)
        self.physics_info.setToolTip(physics_summary(fisica.selected(cfg)))

    def physics_caption(self):
        caption = tr("Calibrar física")
        if self.physics_available:
            caption += " · " + self.physics_key
        self.physics_button.setText(caption)

    def arm_physics(self):
        if self.busy or self.closing or self.catch_pending:
            return
        if not self.physics_available:
            self.physics_dialog()
            return
        cfg = self.engine.CFG
        rod = cfg["rod"]
        own = cfg["presets"].get(rod, {}).get("own_physics", False)
        self.begin(True, (rod if own else "default", self.rod.currentText()), True)

    def physics_dialog(self):
        if self.busy or self.closing or self.catch_pending:
            return
        dialog = PhysicsDialog(self)
        result = dialog.exec()
        if result and not self.closing and not self.busy:
            label = dialog.label.text().strip() or self.rod.currentText()
            self.begin(True, (dialog.target.currentData(), label), result == 2)

    def save_physics(self, target, model):
        cfg = self.engine.CFG
        ref = cfg["physics"]
        self.write(physics_summary(model))
        self.write(tr("Velocidade observada → {:.0f} / ← {:.0f} px/s • resistência {:.2f}/s").format(
            model["peak_right"], model["peak_left"], model["drag"]))
        if ref:
            scale = ref["screen"]/model["screen"]
            self.write(tr("Aceleração vs. padrão → {:+.1%} / ← {:+.1%}. Repita para confirmar.").format(
                scale*model["right"]/ref["right"]-1, scale*model["left"]/ref["left"]-1))
        if target == "compare":
            self.write(tr("Só comparação. Física anterior mantida."))
            return
        if target == "default":
            values = dict(cfg, physics=model)
        else:
            presets = cfg["presets"].copy()
            presets[target] = dict(presets[target], physics=model, own_physics=True)
            values = dict(cfg, presets=presets)
        try:
            save_settings(self.engine, values)
        except (ValueError, OSError) as exc:
            self.write(tr("Erro: {}").format(exc))
            return
        self.physics_status()
        self.write(tr("Física padrão salva.") if target == "default" else tr("Física do perfil salva."))

    def update_preset_actions(self):
        self.physics_status()
        custom = self.rod.currentData() in self.engine.CFG["presets"]
        self.edit_preset.setEnabled(custom)
        self.delete_preset.setEnabled(custom)
        self.rod.setToolTip(self.rod.currentText())

    def save_presets(self, presets, key):
        save_settings(self.engine, dict(self.engine.CFG, presets=presets, rod=key))
        self.refresh_text()
        self.write(tr("Vara selecionada • {}").format(self.rod.currentText()))

    def list_custom_rods(self):
        self.custom_rods.clear()
        for key in self.engine.CFG["presets"]:
            menu = self.custom_rods.addMenu(key.removeprefix("custom:").replace("&", "&&"))
            menu.addAction(tr("Editar perfil") + "…").triggered.connect(
                lambda _, k=key: self.edit_rod(k))
            menu.addAction(tr("Excluir perfil") + "…").triggered.connect(
                lambda _, k=key: self.remove_preset(k))

    def edit_rod(self, key):
        if key in self.engine.CFG["presets"]:
            PresetEditor(self, key).exec()

    def remove_preset(self, key=None):
        if key is None:
            key = self.rod.currentData()
        presets = self.engine.CFG["presets"].copy()
        if key not in presets:
            return
        question = tr("Excluir o perfil “{}”?").format(key.removeprefix("custom:"))
        if W.QMessageBox.question(self, tr("Excluir perfil"), question,
                                  W.QMessageBox.StandardButton.Yes | W.QMessageBox.StandardButton.No,
                                  W.QMessageBox.StandardButton.No) != W.QMessageBox.StandardButton.Yes:
            return
        del presets[key]
        try:
            current = self.engine.CFG["rod"]
            self.save_presets(presets, "normal" if current == key else current)
        except (OSError, ValueError) as exc:
            W.QMessageBox.warning(self, tr("Confira os ajustes"), str(exc))

    def change_rod(self):
        previous = self.engine.CFG["rod"]
        selected = self.rod.currentData()
        if selected == previous:
            return
        try:
            save_settings(self.engine, dict(self.engine.CFG, rod=selected))
        except (OSError, ValueError, TypeError) as exc:
            with C.QSignalBlocker(self.rod):
                self.rod.setCurrentIndex(self.rod.findData(previous))
            W.QMessageBox.warning(self, tr("Confira os ajustes"), str(exc))
            return
        self.update_preset_actions()
        self.write(tr("Vara selecionada • {}").format(self.rod.currentText()))

    def write(self, line):
        self.log.appendPlainText(time.strftime("%H:%M:%S  ") + line)

    def change_limit(self):
        cfg = self.engine.CFG
        try:
            save_settings(self.engine, dict(cfg, infinite=self.infinite.isChecked(),
                                            cycle_limit=self.limit.value()))
        except (ValueError, OSError, TypeError) as exc:
            with C.QSignalBlocker(self.limit), C.QSignalBlocker(self.infinite):
                self.limit.setValue(cfg["cycle_limit"])
                self.infinite.setChecked(cfg["infinite"])
            W.QMessageBox.warning(self, tr("Confira os ajustes"), str(exc))
        self.limit.setEnabled(not self.infinite.isChecked())

    def refresh_stats(self, force=False):
        seconds = self.active_seconds
        if self.active_since is not None:
            seconds += monotonic() - self.active_since
        if not force and int(seconds) == self.displayed_second:
            return
        self.displayed_second = int(seconds)
        hours, remainder = divmod(self.displayed_second, 3600)
        minutes, secs = divmod(remainder, 60)
        self.total.setText(str(self.cycles))
        self.elapsed.setText(f"{hours:02d}:{minutes:02d}:{secs:02d}")
        average = self.cycles * 60 / seconds if seconds > 0 else 0.
        text = f"{average:.2f}"
        self.rate.setText(text.replace(".", ",") if self.engine.CFG["language"] == "pt_BR" else text)

    def clear_count(self):
        # Consuma ciclos já concluídos antes de abrir um novo período de medição.
        self.process_messages()
        self.cycles = 0
        self.active_seconds = 0.
        if self.active_since is not None:
            self.active_since = monotonic()
        self.refresh_stats(force=True)
        self.write(tr("Estatísticas zeradas."))

    def refresh_keys(self):
        for device in self.devices:
            device.close()
        self.devices.clear()
        cfg = self.engine.CFG
        keys = [cfg["key_toggle"], cfg["key_quit"]]
        self.codes = [evdev.ecodes.ecodes[k] for k in keys]
        self.physics_key = next(k for k in ("F7", "F6", "F5") if "KEY_" + k not in keys)
        self.physics_code = evdev.ecodes.ecodes["KEY_" + self.physics_key]
        self.physics_available = False
        for path in evdev.list_devices():
            try:
                device = evdev.InputDevice(path)
                supported = device.capabilities().get(evdev.ecodes.EV_KEY, [])
                if not device.name.startswith("fisch-") and all(k in supported for k in self.codes):
                    self.devices.append(device)
                    self.physics_available |= self.physics_code in supported
                else:
                    device.close()
            except OSError:
                continue
        self.physics_caption()
        if not self.devices and not self.next_keys_check:
            self.write(tr("Teclado indisponível para atalhos. Use os botões."))

    def configure_items(self):
        if not self.busy and HotbarDialog(self).exec():
            self.write(tr("Barra de itens salva."))

    def configure(self):
        if Settings(self).exec():
            self.navigate.clear()
            self.refresh_keys()
            self.write(tr("Ajustes salvos."))

    def snapshot(self):
        if self.busy:
            return
        message = (tr("Ao confirmar, volte ao jogo. Em 4 segundos, segure o clique para lançar. "
                   "O programa registrará a tela durante o lançamento. Depois, marque o interior "
                   "da barra inteira, do topo verde até a base. A imagem fica só na memória."))
        if W.QMessageBox.question(self, tr("Calibrar lançamento"), message) != W.QMessageBox.StandardButton.Yes:
            return
        self.showMinimized()
        C.QTimer.singleShot(4550, self.capture)

    def capture(self):
        if self.busy:
            return
        try:
            image = self.engine.Screen().grab_screen()
            self.showNormal()
            dialog = Settings(self)
            picker = Selection(dialog, image, tr("Marque o interior da barra vertical inteira"))
            if picker.exec():
                dialog.fields["cast_region"].setText(", ".join(map(str, picker.result_area)))
                dialog.fields["cast_mode"].setCurrentIndex(1)
                if dialog.exec():
                    self.refresh_keys()
                    self.write(tr("Calibração salva • barra marcada."))
        except Exception as exc:
            self.showNormal()
            self.write(tr("Falha na captura: {}").format(exc))

    def request_stop(self):
        if not self.stop.is_set():
            self.stop.set()
            self.engine.report("paused", monotonic())
            if self.armed:
                self.armed = False
                self.engine.report("done", monotonic())

    def toggle(self, from_button=False):
        if self.catch_pending is not None:
            if not from_button:
                self.catch_pending.capture_area()
            return
        if self.busy:
            if self.stop.is_set() and not self.closing and not self.calibration:
                # Um segundo F8 durante a liberação do mouse não pode abrir
                # duas sessões nem ser descartado pela sessão anterior.
                self.resume_pending = not self.resume_pending
                self.state.setText(tr("Preparando" if self.resume_pending else "Pausando…"))
                return
            self.request_stop()
            self.state.setText(tr("Pausando…"))
            return
        if self.closing or W.QApplication.activeModalWidget():
            return
        self.begin(from_button or self.isActiveWindow())

    def begin(self, from_button, calibration=None, arm=False):
        self.calibration = calibration
        self.armed = arm
        self.limit.interpretText()
        self.session_cycles = 0
        self.infinite.setEnabled(False)
        self.limit.setEnabled(False)
        self.busy = True
        self.stop.clear()
        self.items_button.setEnabled(False)
        self.presets_button.setEnabled(False)
        self.rod.setEnabled(False)
        self.options.setEnabled(False)
        self.calibrate.setEnabled(False)
        self.physics_button.setEnabled(False)
        self.physics_options.setEnabled(False)
        self.start.setText(tr("Pausar"))
        self.state.setText(tr("Preparando"))
        if arm:
            self.state.setText(tr("Aguardar {}").format(self.physics_key))
            self.write(tr("Calibração pronta. No jogo, pressione {}.").format(self.physics_key))
            self.showMinimized()
            return
        delay = 5 if calibration else self.engine.CFG["start_delay"]
        if not from_button:
            delay = 0
        if from_button:
            self.write(tr("Volte ao jogo • início em {:g} s.").format(delay))
            self.showMinimized()
        threading.Thread(target=self.worker, args=(delay,), daemon=True).start()

    def worker(self, delay):
        try:
            if not self.stop.wait(delay):
                if self.calibration:
                    self.engine.calibrate_physics(self.stop, self.navigate, *self.calibration)
                    return
                self.engine.report("started", monotonic())
                self.engine.session(self.stop, self.navigate)
        except Exception as exc:
            self.engine.log(tr("Erro: {}").format(exc))
        finally:
            self.engine.report("done", monotonic())

    def poll(self):
        self.process_messages()
        if self.closing:
            return
        if self.busy and self.isActiveWindow() and not self.isMinimized() and not self.stop.is_set():
            self.request_stop()
            self.write(tr("Pausa automática ao voltar à janela do Fisch."))
        if not self.devices and not self.busy and monotonic() >= self.next_keys_check:
            self.next_keys_check = monotonic() + 2.
            self.refresh_keys()
        for device in self.devices.copy():
            try:
                for event in device.read():
                    if event.type == evdev.ecodes.EV_KEY and event.value == 1:
                        if event.code == self.codes[1]:
                            self.close()
                            return
                        # No Wayland, o KWin pode retirar o indicador de minimização
                        # enquanto a HUD continua em segundo plano.
                        if event.code == self.physics_code and self.armed and not self.isActiveWindow():
                            self.armed = False
                            self.state.setText(tr("Preparando"))
                            self.write(tr("{} recebido. Iniciando calibração.").format(self.physics_key))
                            threading.Thread(target=self.worker, args=(0,), daemon=True).start()
                        elif event.code == self.codes[0]:
                            # Um mesmo teclado pode expor o evento em dois nós.
                            stamp = event.timestamp() if hasattr(event, "timestamp") else monotonic()
                            last = self.last_toggle_event
                            if last and last[0] is not device and abs(stamp-last[1]) < .06:
                                continue
                            self.last_toggle_event = (device, stamp)
                            self.toggle()
            except BlockingIOError:
                pass
            except OSError:
                self.devices.remove(device)
                device.close()
                if not self.devices:
                    self.physics_available = False
                    self.physics_caption()
                    self.request_stop()
                    self.write(tr("Teclado desconectado. Aguardando reconexão."))
        self.process_messages()
        if self.active_since is not None:
            self.refresh_stats()

    def process_messages(self):
        while not self.messages.empty():
            kind, value = self.messages.get()
            # Os horários vêm da origem dos eventos, não do intervalo do QTimer.
            if kind == "started":
                self.active_since = value
            elif kind in ("paused", "done") and self.active_since is not None:
                self.active_seconds += max(0., value - self.active_since)
                self.active_since = None
                self.refresh_stats(force=True)
            if kind == "log":
                self.write(value)
            elif kind == "phase":
                self.state.setText(value)
            elif kind == "physics" and not self.stop.is_set():
                self.save_physics(*value)
            elif kind == "cycle":
                self.cycles += 1
                self.refresh_stats(force=True)
                self.session_cycles += 1
                if self.engine.CFG["infinite"]:
                    self.write(tr("Ciclo {} concluído • barra encerrada.").format(self.cycles))
                else:
                    self.write(tr("Ciclos nesta sessão • {}/{}").format(
                        self.session_cycles, self.engine.CFG["cycle_limit"]))
            elif kind == "done":
                self.busy = False
                if self.closing:
                    self.close()
                    return
                self.state.setText(tr("Pausado"))
                self.start.setText(tr("Iniciar"))
                self.infinite.setEnabled(True)
                self.limit.setEnabled(not self.infinite.isChecked())
                self.items_button.setEnabled(True)
                self.presets_button.setEnabled(True)
                self.rod.setEnabled(True)
                self.options.setEnabled(True)
                self.calibrate.setEnabled(True)
                self.physics_button.setEnabled(True)
                self.physics_options.setEnabled(True)
                self.calibration = None
                self.write(tr("Pausado."))
                if self.resume_pending:
                    self.resume_pending = False
                    if self.devices and not self.isActiveWindow() and not W.QApplication.activeModalWidget():
                        self.begin(False)
                        return
                if self.isMinimized():
                    self.showNormal()

    def closeEvent(self, event):
        if self.updating:
            event.ignore()
            return
        self.closing = True
        self.request_stop()
        if self.busy:
            event.ignore()
            return
        self.timer.stop()
        for device in self.devices:
            device.close()
        event.accept()


def launch(engine):
    app = W.QApplication(sys.argv[:1])
    app.setApplicationName("Fisch")
    app.setDesktopFileName("local.fisch.Hud")
    app.setWindowIcon(G.QIcon(ICON))
    app.setStyle("Fusion")
    apply_theme(engine.CFG["theme"])
    lock = C.QLockFile(str(Path(os.environ["XDG_RUNTIME_DIR"]) / "fisch-hud.lock"))
    if not lock.tryLock(0):
        W.QMessageBox.information(None, "Fisch", tr("O programa já está aberto."))
        return
    window = Window(engine)
    engine.warmup()
    window.show()
    try:
        app.exec()
    finally:
        engine.cooldown()
        lock.unlock()
    if window.restart_requested:
        try:
            atualizacao.restart(window.pending_update)
        except Exception as exc:
            W.QMessageBox.critical(None, "Fisch", tr("Falha na atualização. Tente novamente.") + "\n" + str(exc))
    elif window.pending_update:
        shutil.rmtree(window.pending_update[0], ignore_errors=True)
