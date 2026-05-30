#!/bin/bash
set -e

echo "================================"
echo "  Manga Translator - Setup"
echo "================================"

# Distro tespiti
if command -v pacman &> /dev/null; then
    DISTRO="arch"
elif command -v apt &> /dev/null; then
    DISTRO="debian"
elif command -v dnf &> /dev/null; then
    DISTRO="fedora"
else
    DISTRO="unknown"
fi

echo "[1/4] Sistem bağımlılıkları kuruluyor ($DISTRO)..."

if [ "$DISTRO" = "arch" ]; then
    sudo pacman -S --noconfirm python-pip python-pyqt5 spectacle
elif [ "$DISTRO" = "debian" ]; then
    sudo apt update
    sudo apt install -y python3-pip python3-pyqt5 spectacle
elif [ "$DISTRO" = "fedora" ]; then
    sudo dnf install -y python3-pip python3-qt5 spectacle
else
    echo "⚠ Desteklenmeyen dağıtım. Lütfen python3, python3-pyqt5 ve spectacle'ı manuel kurun."
fi

echo "[2/4] Python bağımlılıkları kuruluyor..."
pip install -r requirements.txt --break-system-packages 2>/dev/null || \
pip install -r requirements.txt --user

echo "[3/4] API key ayarlanıyor..."
if [ -z "$ANTHROPIC_API_KEY" ]; then
    echo ""
    echo "Anthropic API key'inizi girin (https://console.anthropic.com):"
    read -r api_key
    if [ -n "$api_key" ]; then
        # Fish shell
        if command -v fish &> /dev/null; then
            fish -c "set -Ux ANTHROPIC_API_KEY '$api_key'"
            echo "✓ Fish shell için kaydedildi."
        fi
        # Bash
        echo "export ANTHROPIC_API_KEY=\"$api_key\"" >> ~/.bashrc
        export ANTHROPIC_API_KEY="$api_key"
        echo "✓ Bash için kaydedildi."
    fi
else
    echo "✓ API key zaten mevcut."
fi

echo "[4/4] Masaüstü kısayolu oluşturuluyor..."
INSTALL_DIR="$(cd "$(dirname "$0")" && pwd)"
DESKTOP_FILE="$HOME/.local/share/applications/manga-translator.desktop"
mkdir -p "$HOME/.local/share/applications"
cat > "$DESKTOP_FILE" << EOF
[Desktop Entry]
Name=Manga Translator
Comment=Translate manga pages using Claude AI
Exec=python3 $INSTALL_DIR/translator.py
Icon=$INSTALL_DIR/icon.png
Terminal=false
Type=Application
Categories=Utility;
Keywords=manga;translate;comic;
EOF
chmod +x "$DESKTOP_FILE"
echo "✓ Masaüstü kısayolu oluşturuldu."

echo ""
echo "================================"
echo "  Kurulum tamamlandı! 🎉"
echo "================================"
echo ""
echo "Başlatmak için:"
echo "  python3 $INSTALL_DIR/translator.py"
echo ""
echo "Veya uygulama menüsünden 'Manga Translator' arayın."
