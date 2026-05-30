# 📖 Manga Translator

A desktop overlay that captures a screen region and translates manga/comic speech bubbles using Claude AI. Supports 25+ language pairs.

![Platform](https://img.shields.io/badge/platform-Linux%20(KDE%20Wayland)-blue)
![Python](https://img.shields.io/badge/python-3.10%2B-green)
![License](https://img.shields.io/badge/license-MIT-orange)

---

## ✨ Features

- **Claude Vision AI** — reads and translates speech bubbles directly from images, no OCR needed
- **25+ language pairs** — Japanese, English, Korean, Chinese, Spanish, French, German, Arabic, Russian, Portuguese and more
- **Floating overlay** — draggable, resizable, always on top
- **Translation history** — last 50 translations saved in-session
- **Dark / Light theme**
- **Custom keyboard shortcut** — set any key combo to start/stop translation
- **Region memory** — remembers your last selected area
- **One-click copy** — copy translation to clipboard instantly

---

## 🖥 Requirements

- Linux with KDE Plasma (Wayland)
- Python 3.10+
- [spectacle](https://apps.kde.org/spectacle/) (KDE screenshot tool)
- [Anthropic API key](https://console.anthropic.com) (~$5 credit lasts thousands of pages)

---

## ⚡ Quick Install

```bash
git clone https://github.com/YOUR_USERNAME/manga-translator.git
cd manga-translator
chmod +x setup.sh
./setup.sh
```

The setup script will:
1. Install system dependencies (auto-detects Arch / Debian / Fedora)
2. Install Python packages
3. Ask for your Anthropic API key and save it
4. Create a desktop shortcut in your app menu

---

## 🚀 Manual Install

```bash
# System packages (Arch)
sudo pacman -S python-pip python-pyqt5 spectacle

# System packages (Debian/Ubuntu)
sudo apt install python3-pip python3-pyqt5 spectacle

# Python packages
pip install -r requirements.txt --break-system-packages

# Set API key (fish shell)
set -Ux ANTHROPIC_API_KEY "sk-ant-..."

# Run
python3 translator.py
```

---

## 🎮 How to Use

1. Run `python3 translator.py`
2. Click **Select Region** and drag over the manga page
3. Click **▶ Start** (or press your custom shortcut)
4. The overlay shows the translation — drag it anywhere on screen
5. Click **📋 Copy** to copy the translation

---

## ⚙️ Settings

Open **⚙️ Settings** from the control panel to adjust:

| Setting | Description |
|---|---|
| Theme | Dark / Light |
| Overlay Width | 300–1400px |
| Overlay Height | 150–900px |
| Keyboard Shortcut | Any key combination |

Settings are saved automatically to `~/.manga_translator.json`.

---

## 🌍 Supported Languages

| Source | Target |
|---|---|
| Japanese | Turkish, English, Spanish, French, German, Korean |
| English | Turkish, Spanish, French, German, Korean, Japanese, Chinese, Arabic, Russian, Portuguese |
| Korean | Turkish, English |
| Chinese | Turkish, English |
| Spanish | Turkish, English |
| French | English |
| German | Turkish, English |
| Turkish | English |

---

## 💰 API Cost

Uses `claude-haiku-4-5` — the most affordable Claude model.

- ~500 tokens per page ≈ **$0.0005 per page**
- **$5 credit ≈ 10,000 pages**

---

## 📁 Project Structure

```
manga-translator/
├── translator.py       # Main application
├── requirements.txt    # Python dependencies
├── setup.sh            # Auto-install script
├── LICENSE             # MIT License
└── README.md           # This file
```

---

## 🤝 Contributing

Pull requests are welcome! If you add support for a new platform (GNOME, macOS) or screenshot tool, please open a PR.

---

## 📄 License

MIT — see [LICENSE](LICENSE)
