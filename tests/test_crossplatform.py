"""Sichert ab, dass die Anwendung auf allen drei Plattformen läuft.

Die Anwendung wird auf macOS entwickelt, muss aber auch unter Windows und Linux
starten. Solche Fehler fallen erst auf, wenn jemand die andere Plattform benutzt —
deshalb werden sie hier festgenagelt:

* Ein plattformspezifischer Import auf **Modulebene** lässt den Start auf den anderen
  Systemen scheitern, und zwar sofort beim Import — nicht erst bei der Benutzung.
* Fehlt eine der drei Umsetzungen, merkt man das ebenfalls erst spät.
"""

from __future__ import annotations

import ast
import importlib
import pkgutil
from pathlib import Path

import pytest

import zeiterfassung

PAKET = Path(zeiterfassung.__file__).resolve().parent

#: Module, die es nur auf einzelnen Systemen gibt. Werden sie auf Modulebene
#: importiert, bricht der Start auf allen anderen Systemen ab.
NUR_AUF_EINEM_SYSTEM = {
    "winreg": "Windows",
    "AppKit": "macOS",
    "ApplicationServices": "macOS",
    "Quartz": "macOS",
    "evdev": "Linux",
    "Xlib": "Linux",
    "fcntl": "Unix",
    "pwd": "Unix",
    "grp": "Unix",
}


def _alle_module() -> list[str]:
    """Alle importierbaren Module des Pakets."""
    namen = ["zeiterfassung"]
    for eintrag in pkgutil.walk_packages([str(PAKET)], prefix="zeiterfassung."):
        namen.append(eintrag.name)
    return namen


def _moduldateien() -> list[Path]:
    return sorted(PAKET.rglob("*.py"))


def _schraegstrich_verweise(quelle: str) -> list[int]:
    """Zeilen, in denen ein Pfad per Schrägstrich zusammengesetzt wird.

    Gesucht wird **im Syntaxbaum**, nicht im Text. Eine Textsuche nach ``"/"``
    schlägt auch bei einem Schrägstrich an, der gar kein Pfad ist — als
    Tastenname etwa oder als Satzzeichen.

    Angeschlagen wird nur die Verkettung mit ``+`` und einem alleinstehenden
    ``"/"``. Das ist die Form, in der ein Pfad versehentlich zusammengesetzt
    wird. Ein f-String bleibt außen vor, obwohl dort dasselbe passieren kann:
    ``f"user/{kennung}"`` für ``launchctl`` ist keine Pfadangabe, und ein
    Syntaxbaum kann die beiden nicht auseinanderhalten. Lieber eine Lücke als
    ein Wächter, der richtigen Code anmeckert.

    ``Path("a") / "b"`` bleibt erlaubt: Das ist der Schrägstrich als Operator
    auf ``Path``, nicht als Zeichen in einer Zeichenkette.
    """
    stellen: list[int] = []
    for knoten in ast.walk(ast.parse(quelle)):
        if not isinstance(knoten, ast.BinOp) or not isinstance(knoten.op, ast.Add):
            continue
        if any(
            isinstance(seite, ast.Constant) and seite.value == "/"
            for seite in (knoten.left, knoten.right)
        ):
            stellen.append(knoten.lineno)
    return sorted(set(stellen))


class TestImportierbarkeit:
    """Kein Modul darf beim Import etwas verlangen, das es hier nicht gibt."""

    @pytest.mark.parametrize("name", _alle_module())
    def test_modul_laesst_sich_importieren(self, name):
        # Ein Fehler hier bedeutet: Die Anwendung startet auf diesem System nicht.
        importlib.import_module(name)

    def test_moduldateien_vollstaendig_erfasst(self):
        assert len(_moduldateien()) >= 20


class TestGekapselteImporte:
    """Plattformspezifisches gehört in die Funktion, nicht an den Dateianfang."""

    def _top_level_importe(self, datei: Path) -> set[str]:
        """Alle Module, die auf oberster Ebene importiert werden."""
        baum = ast.parse(datei.read_text(encoding="utf-8"))
        gefunden: set[str] = set()
        for knoten in baum.body:  # nur die oberste Ebene
            if isinstance(knoten, ast.Import):
                for alias in knoten.names:
                    gefunden.add(alias.name.split(".")[0])
            elif isinstance(knoten, ast.ImportFrom) and knoten.module:
                if knoten.level == 0:  # keine relativen Importe
                    gefunden.add(knoten.module.split(".")[0])
        return gefunden

    def test_keine_plattformspezifischen_importe_auf_modulebene(self):
        verstoesse = []
        for datei in _moduldateien():
            verboten = self._top_level_importe(datei) & set(NUR_AUF_EINEM_SYSTEM)
            if verboten:
                verstoesse.append(
                    f"{datei.relative_to(PAKET)}: {', '.join(sorted(verboten))}"
                )
        assert not verstoesse, (
            "Diese Importe gehören in die Funktion, in der sie gebraucht werden — "
            "auf Modulebene verhindern sie den Start auf anderen Systemen:\n"
            + "\n".join(verstoesse)
        )

    def test_pynput_wird_nicht_beim_import_geladen(self):
        """`pynput` zieht plattformspezifische Pakete nach.

        Es darf deshalb nicht am Dateianfang stehen, sondern erst beim Start des
        Listeners geladen werden.
        """
        for datei in _moduldateien():
            if datei.name == "hotkey.py":
                assert "pynput" not in self._top_level_importe(datei), (
                    "pynput gehört in die Funktion, die den Listener startet."
                )


class TestPlattformumsetzungen:
    """Für jede der drei Plattformen gibt es eine Umsetzung."""

    def test_autostart_kennt_alle_drei_systeme(self):
        from zeiterfassung.system import autostart

        assert isinstance(autostart.backend("darwin"), autostart.MacAutostart)
        assert isinstance(autostart.backend("win32"), autostart.WindowsAutostart)
        assert isinstance(autostart.backend("linux"), autostart.LinuxAutostart)

    def test_autostart_faellt_bei_unbekanntem_system_nicht_um(self):
        from zeiterfassung.system import autostart

        ersatz = autostart.backend("irgendein-system")
        assert ersatz.ist_aktiv() is False
        assert ersatz.beschreibung  # eine Meldung für die Oberfläche

    def test_datenverzeichnis_kennt_alle_systeme(self):
        from zeiterfassung.pfade import beschreibe_plattform

        # Läuft hier auf macOS, muss aber für jedes System eine Antwort haben.
        assert beschreibe_plattform() not in ("", "Unbekannte Plattform")


class TestWindowsBesonderheiten:
    """Was unter Windows anders ist als hier."""

    def test_autostart_eintrag_quotet_pfade_mit_leerzeichen(self):
        from zeiterfassung.services.autostart_inhalt import windows_befehl

        befehl = windows_befehl(
            programm=Path("C:/Program Files/Zeiterfassung/zeiterfassung.exe"),
            argumente=["--hintergrund"],
        )
        assert '"C:/Program Files/Zeiterfassung/zeiterfassung.exe"' in befehl.replace("\\", "/")

    def test_start_ohne_konsolenfenster(self):
        """Unter Windows muss das Hauptkommando als gui-script eingetragen sein.

        Ein normales Konsolenprogramm öffnet dort beim Start ein schwarzes Fenster,
        das niemand schließen kann.
        """
        import tomllib

        from zeiterfassung import __file__ as paketdatei

        pyproject = Path(paketdatei).resolve().parent.parent.parent / "pyproject.toml"
        daten = tomllib.loads(pyproject.read_text(encoding="utf-8"))

        gui_skripte = daten["project"].get("gui-scripts", {})
        assert "zeiterfassung" in gui_skripte, (
            "Das Hauptkommando gehört unter [project.gui-scripts], sonst öffnet "
            "Windows ein Konsolenfenster."
        )
        assert daten["project"].get("scripts", {}).get("zeiterfassung") is None

    def test_icondatei_fuer_windows_liegt_vor(self):
        from zeiterfassung.ui.symbole import RESSOURCEN

        assert (RESSOURCEN / "icon.ico").is_file()
        # Eine .ico-Datei braucht mehrere Größen, sonst wirkt sie in Taskleiste
        # oder Explorer unscharf.
        assert (RESSOURCEN / "icon.ico").stat().st_size > 5_000


class TestKeinePlattformAnnahmen:
    """Stellen, an denen sich macOS-Eigenheiten einschleichen könnten."""

    def test_keine_plattformspezifischen_skripte(self):
        """Keine .sh-, .ps1- oder .bat-Dateien im Projektordner.

        Eine Shell-Datei läuft nicht unter Windows, eine PowerShell-Datei nicht unter
        macOS und Linux. Ein „Installationsskript“ wäre damit immer nur für einen Teil
        der Nutzer da. Die Anwendung richtet sich stattdessen selbst ein — der Weg
        über ``uv run zeiterfassung`` ist auf allen drei Systemen derselbe.
        """
        # parents[0] ist das Paket, parents[1] der src-Ordner, parents[2] das Projekt.
        projektordner = Path(zeiterfassung.__file__).resolve().parents[2]
        assert (projektordner / "pyproject.toml").is_file(), (
            f"{projektordner} ist nicht der Projektordner — der Test würde ins Leere greifen."
        )
        gefunden = [
            pfad.name
            for muster in ("*.sh", "*.ps1", "*.bat", "*.cmd")
            for pfad in projektordner.glob(muster)
        ]
        assert not gefunden, (
            "Plattformspezifische Skripte im Projektordner: "
            + ", ".join(sorted(gefunden))
            + " — stattdessen gehört die Einrichtung in die Anwendung selbst."
        )

    def test_keine_macos_pfade_im_code(self):
        verdaechtig = ("/Users/", "/Library/LaunchAgents", "/Applications/")
        for datei in _moduldateien():
            inhalt = datei.read_text(encoding="utf-8")
            # Docstrings dürfen macOS-Pfade nennen — geprüft wird der Code.
            baum = ast.parse(inhalt)
            for knoten in ast.walk(baum):
                if isinstance(knoten, ast.Constant) and isinstance(knoten.value, str):
                    if knoten.value.startswith("#") or "\n" in knoten.value:
                        continue
                    for muster in verdaechtig:
                        if knoten.value.startswith(muster):
                            pytest.fail(
                                f"{datei.relative_to(PAKET)}:{knoten.lineno} enthält "
                                f"den festen Pfad {knoten.value!r}"
                            )

    def test_pfade_werden_ueber_pathlib_gebaut(self):
        """Zusammengesetzte Pfade gehören über ``Path`` gebildet, nicht per Zeichenkette."""
        for datei in _moduldateien():
            stellen = _schraegstrich_verweise(datei.read_text(encoding="utf-8"))
            assert not stellen, (
                f"{datei.relative_to(PAKET)}: Pfade nicht per Schrägstrich "
                f"zusammensetzen (Zeilen {stellen})"
            )

    def test_der_waechter_greift_ueberhaupt(self):
        """Ein Wächter, der nichts findet, weil er nichts sucht, ist wertlos."""
        assert _schraegstrich_verweise('p = ordner + "/" + name')
        assert _schraegstrich_verweise('p = "/" + name')

    def test_der_waechter_schlaegt_bei_keinem_pfad_an(self):
        """Und er darf auch nicht anmeckern, was gar kein Pfad ist.

        Ein Schrägstrich als Tastenname, als Satzzeichen oder in der Domäne von
        ``launchctl`` ist keiner — dort ist er Teil der Syntax und muss bleiben.
        """
        assert not _schraegstrich_verweise('TASTEN = {"/": 44, ".": 47}')
        assert not _schraegstrich_verweise('p = Path("a") / "b"')
        assert not _schraegstrich_verweise('self._rufe("bootstrap", f"user/{kennung}")')
