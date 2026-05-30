import sys
import time
import json
import os
import threading
import subprocess
import tempfile
import hashlib
import base64
import io
import anthropic

from PIL import Image
from PyQt5.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton,
    QComboBox, QRubberBand, QHBoxLayout, QVBoxLayout,
    QScrollArea, QSizeGrip, QSlider, QListWidget,
    QListWidgetItem, QSplitter, QDialog, QDialogButtonBox,
    QKeySequenceEdit, QMessageBox,
)
from PyQt5.QtCore import Qt, QRect, QPoint, pyqtSignal, QObject, QTimer
from PyQt5.QtGui import QFont, QCursor, QKeySequence

# ---------------------------------------------------------------------------
# Sabitler
# ---------------------------------------------------------------------------
CONFIG_FILE = os.path.expanduser("~/.manga_translator.json")
DARK_THEME  = "dark"
LIGHT_THEME = "light"

# (Görünen ad, hedef dil kodu, UI dili)
LANG_OPTIONS = [
    # Türkçe hedef
    ("Japanese → Turkish",  "tr", "tr"),
    ("English → Turkish",   "tr", "tr"),
    ("Korean → Turkish",    "tr", "tr"),
    ("Chinese → Turkish",   "tr", "tr"),
    ("German → Turkish",    "tr", "tr"),
    ("Spanish → Turkish",   "tr", "tr"),
    # İngilizce hedef
    ("Japanese → English",  "en", "en"),
    ("Korean → English",    "en", "en"),
    ("Chinese → English",   "en", "en"),
    ("Spanish → English",   "en", "en"),
    ("French → English",    "en", "en"),
    ("German → English",    "en", "en"),
    ("Turkish → English",   "en", "en"),
    # Diğer hedefler
    ("Japanese → Spanish",  "es", "en"),
    ("Japanese → French",   "fr", "en"),
    ("Japanese → German",   "de", "en"),
    ("Japanese → Korean",   "ko", "en"),
    ("English → Spanish",   "es", "en"),
    ("English → French",    "fr", "en"),
    ("English → German",    "de", "en"),
    ("English → Korean",    "ko", "en"),
    ("English → Japanese",  "ja", "en"),
    ("English → Chinese",   "zh", "en"),
    ("English → Arabic",    "ar", "en"),
    ("English → Russian",   "ru", "en"),
    ("English → Portuguese","pt", "en"),
]

LANG_NAMES = {
    "tr": "Turkish", "en": "English", "ja": "Japanese",
    "ko": "Korean",  "zh": "Chinese", "de": "German",
    "es": "Spanish", "fr": "French",  "ar": "Arabic",
    "ru": "Russian", "pt": "Portuguese",
}

THEMES = {
    DARK_THEME: {
        "overlay_bg":   "rgba(10, 10, 20, 215)",
        "overlay_text": "#e8e8e8",
        "panel_bg":     "#1a1a2e",
        "panel_text":   "#e0e0e0",
        "btn_bg":       "#16213e",
        "btn_border":   "#0f3460",
        "btn_hover":    "#0f3460",
        "btn_press":    "#e94560",
        "history_bg":   "#12122a",
        "history_sel":  "#0f3460",
    },
    LIGHT_THEME: {
        "overlay_bg":   "rgba(240, 240, 255, 230)",
        "overlay_text": "#111111",
        "panel_bg":     "#f0f0f8",
        "panel_text":   "#111111",
        "btn_bg":       "#dde3f5",
        "btn_border":   "#99aadd",
        "btn_hover":    "#99aadd",
        "btn_press":    "#e94560",
        "history_bg":   "#e8eaf6",
        "history_sel":  "#99aadd",
    },
}

def get_theme():
    return THEMES.get(config.get("theme", DARK_THEME), THEMES[DARK_THEME])

# ---------------------------------------------------------------------------
# Ayar yöneticisi — thread-safe
# ---------------------------------------------------------------------------
class Config:
    def __init__(self):
        self._lock = threading.Lock()
        self.data  = {
            "region":       None,
            "theme":        DARK_THEME,
            "overlay_w":    820,
            "overlay_h":    400,
            "overlay_x":    50,
            "overlay_y":    50,
            "lang_index":   0,
            "shortcut_seq": "Space",
            "shortcut_key": Qt.Key_Space,
            "shortcut_mod": int(Qt.NoModifier),
        }
        self.load()

    def load(self):
        try:
            with open(CONFIG_FILE) as f:
                loaded = json.load(f)
            with self._lock:
                self.data.update(loaded)
        except Exception:
            pass

    def save(self):
        try:
            with self._lock:
                data_copy = dict(self.data)
            with open(CONFIG_FILE, "w") as f:
                json.dump(data_copy, f, indent=2)
        except Exception:
            pass

    def get(self, key, default=None):
        with self._lock:
            return self.data.get(key, default)

    def set(self, key, value, save=True):
        with self._lock:
            self.data[key] = value
        if save:
            self.save()

config = Config()

# ---------------------------------------------------------------------------
# API key kontrolü
# ---------------------------------------------------------------------------
def check_api_key() -> bool:
    key = os.environ.get("ANTHROPIC_API_KEY", "")
    return bool(key and key.startswith("sk-"))

# ---------------------------------------------------------------------------
# Ekran yakalama — platform kontrolü
# ---------------------------------------------------------------------------
def check_spectacle():
    """Uygulama başlangıcında bir kez çağrılır."""
    result = subprocess.run(["which", "spectacle"], capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(
            "spectacle bulunamadı.\n"
            "Dağıtımınızın paket yöneticisiyle kurun:\n"
            "  Arch:   sudo pacman -S spectacle\n"
            "  Debian: sudo apt install spectacle\n"
            "  Fedora: sudo dnf install spectacle"
        )


def capture_screen(region: dict) -> "Image.Image | None":
    """Spectacle ile tam ekran yakala, Pillow ile kırp."""
    if not region:
        return None

    tmp = tempfile.mktemp(suffix=".png")
    try:
        r = subprocess.run(
            ["spectacle", "-f", "-b", "-n", "-o", tmp],
            capture_output=True, timeout=15
        )
        if r.returncode != 0 or not os.path.exists(tmp):
            raise RuntimeError(f"spectacle hatası: {r.stderr.decode()[:100]}")

        # .copy() ile dosyadan bağımsız hale getir — Windows uyumluluğu
        img = Image.open(tmp).copy()
        x, y, w, h = region["left"], region["top"], region["width"], region["height"]
        cropped = img.crop((x, y, x + w, y + h))
        return cropped
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)

# ---------------------------------------------------------------------------
# Claude API
# ---------------------------------------------------------------------------
def read_and_translate_image(pil_image: "Image.Image", target_lang: str = "tr") -> tuple:
    """PIL görüntüsünü Claude'a gönder, (orijinal, çeviri) döndür."""
    lang_name = LANG_NAMES.get(target_lang, target_lang)

    buf = io.BytesIO()
    pil_image.save(buf, format="PNG")
    img_data = base64.b64encode(buf.getvalue()).decode("utf-8")

    client  = anthropic.Anthropic()
    message = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1024,
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": "image/png", "data": img_data},
                },
                {
                    "type": "text",
                    "text": (
                        f"Read all text from the speech bubbles in this manga/comic page "
                        f"and translate them into {lang_name}.\n\n"
                        f"Respond in this format:\n"
                        f"ORIGINAL:\n[text from each bubble, one per line]\n\n"
                        f"TRANSLATION:\n[translated text, same order]"
                    ),
                },
            ],
        }],
    )

    response = message.content[0].text
    if "TRANSLATION:" in response:
        parts       = response.split("TRANSLATION:")
        original    = parts[0].replace("ORIGINAL:", "").strip()
        translation = parts[1].strip()
    elif "ÇEVİRİ:" in response:
        parts       = response.split("ÇEVİRİ:")
        original    = parts[0].replace("ORİJİNAL:", "").strip()
        translation = parts[1].strip()
    else:
        original    = ""
        translation = response.strip()

    return original, translation

# ---------------------------------------------------------------------------
# Bridge
# ---------------------------------------------------------------------------
class Bridge(QObject):
    text_ready = pyqtSignal(str)

# ---------------------------------------------------------------------------
# Overlay penceresi
# ---------------------------------------------------------------------------
class OverlayWindow(QWidget):

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)

        x = config.get("overlay_x", 50)
        y = config.get("overlay_y", 50)
        w = config.get("overlay_w", 820)
        h = config.get("overlay_h", 400)
        self.setGeometry(x, y, w, h)
        self.setMinimumSize(300, 150)

        self._drag_pos = None
        self._history  = []

        t = get_theme()

        self.container = QWidget(self)
        self.container.setGeometry(0, 0, w, h)
        self.container.setStyleSheet(
            f"background-color: {t['overlay_bg']}; border-radius: 16px;"
        )

        layout = QVBoxLayout(self.container)
        layout.setContentsMargins(12, 12, 12, 8)
        layout.setSpacing(6)

        splitter = QSplitter(Qt.Vertical)
        splitter.setStyleSheet(
            "QSplitter::handle { background: rgba(255,255,255,40); height: 4px; }"
        )

        # Mevcut çeviri
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("""
            QScrollArea { background: transparent; border: none; }
            QScrollBar:vertical { background: rgba(255,255,255,20); width: 6px; border-radius: 3px; }
            QScrollBar::handle:vertical { background: rgba(255,255,255,100); border-radius: 3px; }
        """)
        self.label = QLabel("Bölge seçip çeviriyi başlatın…")
        self.label.setStyleSheet(
            f"color: {t['overlay_text']}; background: transparent; padding: 4px;"
        )
        self.label.setWordWrap(True)
        self.label.setFont(QFont("Consolas", 12))
        self.label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        scroll.setWidget(self.label)
        splitter.addWidget(scroll)

        # Geçmiş
        self.history_list = QListWidget()
        self.history_list.setStyleSheet(f"""
            QListWidget {{
                background: {t['history_bg']}; color: {t['overlay_text']};
                border: none; border-radius: 8px; font-size: 11px;
            }}
            QListWidget::item:selected {{ background: {t['history_sel']}; }}
            QListWidget::item {{ padding: 4px; border-bottom: 1px solid rgba(255,255,255,20); }}
        """)
        self.history_list.itemClicked.connect(self._on_history_click)
        splitter.addWidget(self.history_list)
        splitter.setSizes([260, 100])
        layout.addWidget(splitter)

        # Alt butonlar
        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self.copy_btn  = QPushButton("📋 Kopyala")
        self.clear_btn = QPushButton("🗑 Geçmişi Temizle")
        self.copy_btn.clicked.connect(self.copy_text)
        self.clear_btn.clicked.connect(self.clear_history)
        for btn in (self.copy_btn, self.clear_btn):
            btn.setStyleSheet(f"""
                QPushButton {{
                    background: rgba(255,255,255,25); color: {t['overlay_text']};
                    border: none; border-radius: 8px; padding: 5px 10px; font-size: 11px;
                }}
                QPushButton:hover   {{ background: rgba(255,255,255,50); }}
                QPushButton:pressed {{ background: rgba(255,255,255,80); }}
            """)
            btn_row.addWidget(btn)
        layout.addLayout(btn_row)

        grip = QSizeGrip(self)
        grip.setStyleSheet("background: transparent;")
        layout.addWidget(grip, 0, Qt.AlignBottom | Qt.AlignRight)

        self._current_text = ""
        self.show()

    def resizeEvent(self, event):
        self.container.setGeometry(0, 0, self.width(), self.height())
        config.set("overlay_w", self.width(), save=False)
        config.set("overlay_h", self.height(), save=False)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPos() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_pos and event.buttons() == Qt.LeftButton:
            self.move(event.globalPos() - self._drag_pos)

    def mouseReleaseEvent(self, event):
        if self._drag_pos:
            # Sadece bırakınca kaydet (her pixel'de değil)
            config.set("overlay_x", self.x(), save=False)
            config.set("overlay_y", self.y(), save=False)
            config.save()
        self._drag_pos = None

    def update_text(self, text: str):
        self._current_text = text
        self.label.setText(text)
        short = text[:80].replace("\n", " ")
        self._history.insert(0, text)
        if len(self._history) > 50:
            self._history.pop()
        self.history_list.insertItem(0, QListWidgetItem(short))

    def _on_history_click(self, item):
        idx = self.history_list.row(item)
        if 0 <= idx < len(self._history):
            self.label.setText(self._history[idx])

    def copy_text(self):
        QApplication.clipboard().setText(self._current_text)
        self.copy_btn.setText("✅ Kopyalandı!")
        QTimer.singleShot(2000, lambda: self.copy_btn.setText("📋 Kopyala"))

    def clear_history(self):
        self._history.clear()
        self.history_list.clear()

    def apply_theme(self):
        t = get_theme()
        self.container.setStyleSheet(
            f"background-color: {t['overlay_bg']}; border-radius: 16px;"
        )
        self.label.setStyleSheet(
            f"color: {t['overlay_text']}; background: transparent; padding: 4px;"
        )

# ---------------------------------------------------------------------------
# Bölge seçici
# ---------------------------------------------------------------------------
class RegionSelector(QWidget):
    def __init__(self):
        super().__init__()
        self.start = QPoint()
        self.end   = QPoint()
        self.rubberBand = QRubberBand(QRubberBand.Rectangle, self)
        self.setWindowOpacity(0.35)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.showFullScreen()
        self.setCursor(QCursor(Qt.CrossCursor))
        self.setStyleSheet("background-color: black;")

    def mousePressEvent(self, event):
        self.start = event.pos()
        self.rubberBand.setGeometry(QRect(self.start, QPoint()))
        self.rubberBand.show()

    def mouseMoveEvent(self, event):
        self.rubberBand.setGeometry(QRect(self.start, event.pos()).normalized())

    def mouseReleaseEvent(self, event):
        self.end = event.pos()
        self.close()

    def get_region(self):
        x1 = min(self.start.x(), self.end.x())
        y1 = min(self.start.y(), self.end.y())
        x2 = max(self.start.x(), self.end.x())
        y2 = max(self.start.y(), self.end.y())
        return {"left": x1, "top": y1, "width": max(x2-x1, 1), "height": max(y2-y1, 1)}


# ---------------------------------------------------------------------------
# Karşılama ekranı — ilk açılışta ana dil seçimi
# ---------------------------------------------------------------------------
UI_LANGUAGES = {
    "English":    "en",
    "Türkçe":     "tr",
    "Español":    "es",
    "Français":   "fr",
    "Deutsch":    "de",
    "日本語":      "ja",
    "한국어":      "ko",
    "中文":        "zh",
    "Русский":    "ru",
    "العربية":    "ar",
    "Português":  "pt",
}

UI_STRINGS = {
    "en": {
        "welcome_title":   "Welcome to Manga Translator",
        "welcome_label":   "Select your language:",
        "welcome_btn":     "Get Started →",
        "welcome_note":    "You can change this later in Settings.",
    },
    "tr": {
        "welcome_title":   "Manga Translator'a Hoş Geldiniz",
        "welcome_label":   "Dilinizi seçin:",
        "welcome_btn":     "Başla →",
        "welcome_note":    "Bunu daha sonra Ayarlar'dan değiştirebilirsiniz.",
    },
    "es": {
        "welcome_title":   "Bienvenido a Manga Translator",
        "welcome_label":   "Selecciona tu idioma:",
        "welcome_btn":     "Comenzar →",
        "welcome_note":    "Puedes cambiarlo más tarde en Configuración.",
    },
    "fr": {
        "welcome_title":   "Bienvenue dans Manga Translator",
        "welcome_label":   "Choisissez votre langue :",
        "welcome_btn":     "Commencer →",
        "welcome_note":    "Vous pouvez le modifier plus tard dans Paramètres.",
    },
    "de": {
        "welcome_title":   "Willkommen bei Manga Translator",
        "welcome_label":   "Sprache auswählen:",
        "welcome_btn":     "Loslegen →",
        "welcome_note":    "Sie können dies später in den Einstellungen ändern.",
    },
    "ja": {
        "welcome_title":   "Manga Translatorへようこそ",
        "welcome_label":   "言語を選択してください：",
        "welcome_btn":     "始める →",
        "welcome_note":    "後で設定から変更できます。",
    },
    "ko": {
        "welcome_title":   "Manga Translator에 오신 것을 환영합니다",
        "welcome_label":   "언어를 선택하세요:",
        "welcome_btn":     "시작하기 →",
        "welcome_note":    "나중에 설정에서 변경할 수 있습니다.",
    },
    "zh": {
        "welcome_title":   "欢迎使用 Manga Translator",
        "welcome_label":   "请选择您的语言：",
        "welcome_btn":     "开始 →",
        "welcome_note":    "您可以稍后在设置中更改。",
    },
    "ru": {
        "welcome_title":   "Добро пожаловать в Manga Translator",
        "welcome_label":   "Выберите язык:",
        "welcome_btn":     "Начать →",
        "welcome_note":    "Вы можете изменить это позже в настройках.",
    },
    "ar": {
        "welcome_title":   "مرحبًا بك في Manga Translator",
        "welcome_label":   "اختر لغتك:",
        "welcome_btn":     "ابدأ →",
        "welcome_note":    "يمكنك تغيير ذلك لاحقًا في الإعدادات.",
    },
    "pt": {
        "welcome_title":   "Bem-vindo ao Manga Translator",
        "welcome_label":   "Selecione seu idioma:",
        "welcome_btn":     "Começar →",
        "welcome_note":    "Você pode alterar isso mais tarde nas Configurações.",
    },
}

def get_ui(key: str) -> str:
    lang = config.get("ui_lang", "en")
    return UI_STRINGS.get(lang, UI_STRINGS["en"]).get(key, key)


class WelcomeDialog(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Manga Translator")
        self.setFixedSize(420, 380)
        self.setWindowFlags(Qt.Dialog | Qt.WindowTitleHint)
        self.setStyleSheet("""
            QDialog { background: #1a1a2e; color: #e0e0e0; }
            QLabel  { color: #e0e0e0; }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(16)

        # Başlık
        title = QLabel("📖 Manga Translator")
        title.setFont(QFont("Arial", 20, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("color: #e94560; margin-bottom: 4px;")
        layout.addWidget(title)

        subtitle = QLabel("Select your language / Dilinizi seçin")
        subtitle.setAlignment(Qt.AlignCenter)
        subtitle.setStyleSheet("color: #aaaaaa; font-size: 12px;")
        layout.addWidget(subtitle)

        # Dil butonları grid
        from PyQt5.QtWidgets import QGridLayout
        grid_widget = QWidget()
        grid = QGridLayout(grid_widget)
        grid.setSpacing(8)

        self.selected_lang = config.get("ui_lang", "en")

        self.buttons = {}
        for i, (lang_name, lang_code) in enumerate(UI_LANGUAGES.items()):
            btn = QPushButton(lang_name)
            btn.setCheckable(True)
            btn.setChecked(lang_code == self.selected_lang)
            btn.setFixedHeight(40)
            btn.clicked.connect(lambda checked, lc=lang_code: self._select(lc))
            btn.setStyleSheet("""
                QPushButton {
                    background: #16213e; color: #e0e0e0;
                    border: 1px solid #0f3460; border-radius: 8px;
                    font-size: 13px; padding: 4px;
                }
                QPushButton:hover   { background: #0f3460; }
                QPushButton:checked {
                    background: #e94560; border-color: #e94560;
                    color: white; font-weight: bold;
                }
            """)
            row, col = divmod(i, 3)
            grid.addWidget(btn, row, col)
            self.buttons[lang_code] = btn

        layout.addWidget(grid_widget)

        # Not
        self.note = QLabel("You can change this later in Settings.")
        self.note.setAlignment(Qt.AlignCenter)
        self.note.setStyleSheet("color: #888888; font-size: 11px;")
        layout.addWidget(self.note)

        # Başla butonu
        self.start_btn = QPushButton("Get Started →")
        self.start_btn.setFixedHeight(44)
        self.start_btn.setStyleSheet("""
            QPushButton {
                background: #e94560; color: white;
                border: none; border-radius: 10px;
                font-size: 15px; font-weight: bold;
            }
            QPushButton:hover { background: #c73652; }
        """)
        self.start_btn.clicked.connect(self.accept)
        layout.addWidget(self.start_btn)

        self._select(self.selected_lang)

    def _select(self, lang_code: str):
        self.selected_lang = lang_code
        for lc, btn in self.buttons.items():
            btn.setChecked(lc == lang_code)
        strings = UI_STRINGS.get(lang_code, UI_STRINGS["en"])
        self.start_btn.setText(strings["welcome_btn"])
        self.note.setText(strings["welcome_note"])

    def get_selected(self) -> str:
        return self.selected_lang

# ---------------------------------------------------------------------------
# Ayarlar penceresi
# ---------------------------------------------------------------------------
class SettingsDialog(QDialog):
    def __init__(self, panel, overlay):
        super().__init__(panel)
        self.panel   = panel
        self.overlay = overlay
        self.setWindowTitle("Ayarlar")
        self.setFixedSize(300, 320)

        t = get_theme()
        self.setStyleSheet(f"""
            QDialog, QWidget {{ background:{t['panel_bg']}; color:{t['panel_text']}; }}
            QPushButton {{ background:{t['btn_bg']}; border:1px solid {t['btn_border']}; border-radius:6px; padding:6px; }}
            QPushButton:hover   {{ background:{t['btn_hover']}; }}
            QPushButton:pressed {{ background:{t['btn_press']}; }}
            QSlider::groove:horizontal {{ background:{t['btn_bg']}; height:4px; border-radius:2px; }}
            QSlider::handle:horizontal {{ background:{t['btn_hover']}; width:14px; height:14px; margin:-5px 0; border-radius:7px; }}
            QLabel {{ font-size:11px; }}
        """)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(16, 16, 16, 16)

        # Tema
        theme_row = QHBoxLayout()
        theme_row.addWidget(QLabel("Tema:"))
        self.theme_btn = QPushButton(
            "🌙 Karanlık" if config.get("theme") == DARK_THEME else "☀️ Aydınlık"
        )
        self.theme_btn.clicked.connect(self._toggle_theme)
        theme_row.addWidget(self.theme_btn)
        layout.addLayout(theme_row)

        # Genişlik
        layout.addWidget(QLabel("Overlay Genişliği:"))
        self.width_slider = QSlider(Qt.Horizontal)
        self.width_slider.setRange(300, 1400)
        self.width_slider.setValue(config.get("overlay_w", 820))
        self.width_slider.valueChanged.connect(lambda v: overlay.resize(v, overlay.height()))
        layout.addWidget(self.width_slider)

        # Yükseklik
        layout.addWidget(QLabel("Overlay Yüksekliği:"))
        self.height_slider = QSlider(Qt.Horizontal)
        self.height_slider.setRange(150, 900)
        self.height_slider.setValue(config.get("overlay_h", 400))
        self.height_slider.valueChanged.connect(lambda v: overlay.resize(overlay.width(), v))
        layout.addWidget(self.height_slider)

        # Klavye kısayolu
        layout.addWidget(QLabel("Hızlı Çeviri Kısayolu:"))
        self.key_edit = QKeySequenceEdit()
        self.key_edit.setKeySequence(QKeySequence(config.get("shortcut_seq", "Space")))
        self.key_edit.setStyleSheet(f"""
            QKeySequenceEdit {{
                background:{t['btn_bg']}; color:{t['panel_text']};
                border:1px solid {t['btn_border']}; border-radius:6px; padding:4px;
            }}
        """)
        layout.addWidget(self.key_edit)

        btns = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Close)
        btns.button(QDialogButtonBox.Save).setText("💾 Kaydet")
        btns.button(QDialogButtonBox.Close).setText("Kapat")
        btns.accepted.connect(self._save)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def _toggle_theme(self):
        new_theme = LIGHT_THEME if config.get("theme") == DARK_THEME else DARK_THEME
        config.set("theme", new_theme)
        self.theme_btn.setText("🌙 Karanlık" if new_theme == DARK_THEME else "☀️ Aydınlık")
        self.panel._apply_theme()
        self.overlay.apply_theme()

    def _save(self):
        seq = self.key_edit.keySequence()
        if not seq.isEmpty():
            config.set("shortcut_seq", seq.toString())
            config.set("shortcut_key", seq[0] & 0x01FFFFFF)
            config.set("shortcut_mod", seq[0] & 0xFE000000)
        config.set("overlay_w", self.width_slider.value())
        config.set("overlay_h", self.height_slider.value())
        self.accept()

# ---------------------------------------------------------------------------
# Kontrol paneli
# ---------------------------------------------------------------------------
class ControlPanel(QWidget):

    def __init__(self, overlay: OverlayWindow):
        super().__init__()
        self.overlay = overlay
        self.region  = config.get("region")
        self.engine  = None

        self.setWindowTitle("Translator")
        self.setFixedSize(240, 200)
        self._apply_theme()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        self.lang_combo = QComboBox()
        for label, _, _ in LANG_OPTIONS:
            self.lang_combo.addItem(label)
        self.lang_combo.setCurrentIndex(config.get("lang_index", 0))
        self.lang_combo.currentIndexChanged.connect(lambda i: config.set("lang_index", i))
        layout.addWidget(self.lang_combo)

        self.select_btn = QPushButton("📐 Bölge Seç")
        self.select_btn.clicked.connect(self.select_region)
        layout.addWidget(self.select_btn)

        btn_row = QHBoxLayout()
        self.start_btn = QPushButton("▶ Başlat")
        self.stop_btn  = QPushButton("⏹ Durdur")
        self.stop_btn.setEnabled(False)
        self.start_btn.clicked.connect(self.on_start)
        self.stop_btn.clicked.connect(self.on_stop)
        btn_row.addWidget(self.start_btn)
        btn_row.addWidget(self.stop_btn)
        layout.addLayout(btn_row)

        self.settings_btn = QPushButton("⚙️ Ayarlar")
        self.settings_btn.clicked.connect(self.open_settings)
        layout.addWidget(self.settings_btn)

        self.status = QLabel(
            f"Bölge: {self.region['width']}×{self.region['height']} px"
            if self.region else "Bölge seçilmedi"
        )
        self.status.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.status)

        self.show()

    def _apply_theme(self):
        t = get_theme()
        self.setStyleSheet(f"""
            QWidget     {{ background:{t['panel_bg']}; color:{t['panel_text']}; }}
            QPushButton {{ background:{t['btn_bg']}; border:1px solid {t['btn_border']}; border-radius:6px; padding:6px; }}
            QPushButton:hover   {{ background:{t['btn_hover']}; }}
            QPushButton:pressed {{ background:{t['btn_press']}; }}
            QComboBox   {{ background:{t['btn_bg']}; border:1px solid {t['btn_border']}; border-radius:6px; padding:4px; }}
            QLabel {{ font-size:11px; }}
        """)

    def keyPressEvent(self, event):
        shortcut_key = config.get("shortcut_key", Qt.Key_Space)
        shortcut_mod = config.get("shortcut_mod", int(Qt.NoModifier))
        if event.key() == shortcut_key and int(event.modifiers()) == shortcut_mod:
            if self.start_btn.isEnabled():
                self.on_start()
            else:
                self.on_stop()

    def open_settings(self):
        dlg = SettingsDialog(self, self.overlay)
        dlg.exec_()

    def current_langs(self):
        idx = self.lang_combo.currentIndex()
        _, target_lang, _ = LANG_OPTIONS[idx]
        return "", target_lang

    def select_region(self):
        self.hide()
        selector = RegionSelector()
        while selector.isVisible():
            QApplication.processEvents()
            time.sleep(0.01)
        self.region = selector.get_region()
        config.set("region", self.region)
        self.status.setText(f"Bölge: {self.region['width']}×{self.region['height']} px")
        self.show()

    def on_start(self):
        if not self.region:
            self.status.setText("Önce bölge seçin!")
            return
        if self.engine:
            self.engine.paused = False
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.status.setText("Çeviri aktif…")

    def on_stop(self):
        if self.engine:
            self.engine.paused = True
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.status.setText("Durduruldu")

# ---------------------------------------------------------------------------
# Çeviri motoru
# ---------------------------------------------------------------------------
class TranslatorEngine:
    def __init__(self, bridge: Bridge, panel: ControlPanel):
        self.bridge    = bridge
        self.panel     = panel
        self.running   = True
        self.paused    = True
        self.last_hash = ""

    def loop(self):
        while self.running:
            try:
                if self.paused or not self.panel.region:
                    time.sleep(0.5)
                    continue

                # Yükleniyor göstergesi
                self.bridge.text_ready.emit("⏳ Ekran yakalanıyor...")

                try:
                    pil_img = capture_screen(self.panel.region)
                except RuntimeError as e:
                    self.bridge.text_ready.emit(f"❌ {e}")
                    time.sleep(3)
                    continue

                if pil_img is None:
                    time.sleep(2)
                    continue

                # Aynı görüntüyü tekrar çevirme
                img_hash = hashlib.md5(pil_img.tobytes()).hexdigest()
                if img_hash == self.last_hash:
                    time.sleep(2)
                    continue
                self.last_hash = img_hash

                _, target_lang = self.panel.current_langs()
                self.bridge.text_ready.emit("⏳ Claude'a gönderiliyor...")

                original, translated = read_and_translate_image(pil_img, target_lang)

                final = (
                    "TRANSLATION:\n" + translated[:800]
                    + "\n\n───────────────\nORIGINAL:\n" + original[:400]
                )
                self.bridge.text_ready.emit(final)

            except Exception as exc:
                self.bridge.text_ready.emit(f"❌ Hata: {exc}")

            time.sleep(2)

# ---------------------------------------------------------------------------
# Giriş noktası
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    app = QApplication(sys.argv)

    # İlk açılışta dil seçim ekranı
    if not config.get("ui_lang"):
        welcome = WelcomeDialog()
        if welcome.exec_() == QDialog.Accepted:
            config.set("ui_lang", welcome.get_selected())
        else:
            sys.exit(0)

    # Spectacle kontrolü
    try:
        check_spectacle()
    except RuntimeError as e:
        msg = QMessageBox()
        msg.setWindowTitle("Spectacle Bulunamadı")
        msg.setIcon(QMessageBox.Critical)
        msg.setText(str(e))
        msg.exec_()
        sys.exit(1)

    # API key kontrolü
    if not check_api_key():
        msg = QMessageBox()
        msg.setWindowTitle("API Key Bulunamadı")
        msg.setIcon(QMessageBox.Critical)
        msg.setText(
            "ANTHROPIC_API_KEY ortam değişkeni bulunamadı veya geçersiz.\n\n"
            "Fish shell için terminale şunu yazın:\n"
            "set -Ux ANTHROPIC_API_KEY \"sk-ant-...\"\n\n"
            "Sonra uygulamayı yeniden başlatın."
        )
        msg.exec_()
        sys.exit(1)

    bridge  = Bridge()
    overlay = OverlayWindow()
    panel   = ControlPanel(overlay)
    engine  = TranslatorEngine(bridge, panel)
    panel.engine = engine

    bridge.text_ready.connect(overlay.update_text)

    thread = threading.Thread(target=engine.loop, daemon=True)
    thread.start()

    sys.exit(app.exec_())
