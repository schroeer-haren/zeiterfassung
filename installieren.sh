#!/usr/bin/env sh
#
# Richtet die Zeiterfassung ein — für macOS und Linux.
#
# Das Skript prüft, ob das Werkzeug `uv` vorhanden ist, installiert die Anwendung
# als Kommando in den Suchpfad und startet sie anschließend. Beim ersten Start
# führt die Anwendung dann durch die Einrichtung (Arbeitszeit, Autostart,
# Tastenkürzel).
#
# Aufruf:
#     ./installieren.sh
#
# Unter Windows entsprechend `installieren.ps1`.

set -eu

PROJEKTORDNER=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$PROJEKTORDNER"

echo "Zeiterfassung einrichten"
echo "========================"
echo

# -- 1. uv vorhanden? ---------------------------------------------------------
if ! command -v uv >/dev/null 2>&1; then
    echo "Das Werkzeug „uv“ fehlt. Es bringt Python und alle Abhängigkeiten mit"
    echo "und wird einmalig gebraucht."
    echo
    printf "Soll es jetzt installiert werden? [j/n] "
    read -r antwort
    case "$antwort" in
        j|J|y|Y)
            echo
            echo "Installiere uv …"
            curl -LsSf https://astral.sh/uv/install.sh | sh
            # uv landet in ~/.local/bin; für diese Sitzung in den Suchpfad aufnehmen.
            PATH="$HOME/.local/bin:$PATH"
            export PATH
            if ! command -v uv >/dev/null 2>&1; then
                echo
                echo "uv wurde installiert, ist aber in dieser Sitzung noch nicht"
                echo "auffindbar. Bitte das Terminal neu öffnen und das Skript"
                echo "erneut starten."
                exit 1
            fi
            ;;
        *)
            echo
            echo "Ohne uv geht es nicht. Es lässt sich jederzeit nachinstallieren:"
            echo "    curl -LsSf https://astral.sh/uv/install.sh | sh"
            exit 1
            ;;
    esac
fi

echo "uv gefunden: $(command -v uv)"
echo

# -- 2. Installieren ----------------------------------------------------------
echo "Installiere die Anwendung …"
uv tool install --force . 2>&1 | sed 's/^/    /'
echo

# -- 3. Prüfen, ob das Kommando erreichbar ist -------------------------------
ZEITERFASSUNG="$HOME/.local/bin/zeiterfassung"
if [ ! -x "$ZEITERFASSUNG" ]; then
    echo "Die Installation lief durch, aber das Kommando wurde nicht gefunden."
    echo "Bitte nachsehen unter: $HOME/.local/bin"
    exit 1
fi
echo "Kommando eingerichtet: $ZEITERFASSUNG"
echo

# -- 4. Suchpfad prüfen -------------------------------------------------------
case ":$PATH:" in
    *":$HOME/.local/bin:"*) ;;
    *)
        echo "Hinweis: $HOME/.local/bin liegt nicht im Suchpfad."
        echo "Damit „zeiterfassung“ überall funktioniert, in die Shell-Konfiguration"
        echo "aufnehmen — je nach Shell:"
        echo "    echo 'export PATH=\"\$HOME/.local/bin:\$PATH\"' >> ~/.zshrc     # zsh"
        echo "    echo 'export PATH=\"\$HOME/.local/bin:\$PATH\"' >> ~/.bashrc    # bash"
        echo
        ;;
esac

# -- 5. Starten ---------------------------------------------------------------
echo "Fertig. Die Anwendung startet jetzt und führt durch die Einrichtung."
echo
"$ZEITERFASSUNG" &
