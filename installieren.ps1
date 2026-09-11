# Richtet die Zeiterfassung ein — für Windows.
#
# Das Skript prüft, ob das Werkzeug `uv` vorhanden ist, installiert die Anwendung
# als Kommando und startet sie anschließend. Beim ersten Start führt die Anwendung
# dann durch die Einrichtung (Arbeitszeit, Autostart, Tastenkürzel).
#
# Aufruf in der PowerShell:
#     .\installieren.ps1
#
# Falls die Ausführung gesperrt ist:
#     powershell -ExecutionPolicy ByPass -File .\installieren.ps1

$ErrorActionPreference = "Stop"

$Projektordner = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Projektordner

Write-Host "Zeiterfassung einrichten"
Write-Host "========================"
Write-Host ""

# -- 1. uv vorhanden? ---------------------------------------------------------
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "Das Werkzeug 'uv' fehlt. Es bringt Python und alle Abhängigkeiten mit"
    Write-Host "und wird einmalig gebraucht."
    Write-Host ""
    $antwort = Read-Host "Soll es jetzt installiert werden? [j/n]"

    if ($antwort -notmatch '^[jJyY]') {
        Write-Host ""
        Write-Host "Ohne uv geht es nicht. Es lässt sich jederzeit nachinstallieren:"
        Write-Host '    powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"'
        exit 1
    }

    Write-Host ""
    Write-Host "Installiere uv …"
    Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression

    # uv landet in %USERPROFILE%\.local\bin; für diese Sitzung aufnehmen.
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"

    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        Write-Host ""
        Write-Host "uv wurde installiert, ist aber in dieser Sitzung noch nicht auffindbar."
        Write-Host "Bitte die PowerShell neu öffnen und das Skript erneut starten."
        exit 1
    }
}

Write-Host "uv gefunden: $((Get-Command uv).Source)"
Write-Host ""

# -- 2. Installieren ----------------------------------------------------------
Write-Host "Installiere die Anwendung …"
uv tool install --force .
Write-Host ""

# -- 3. Prüfen, ob das Kommando erreichbar ist -------------------------------
$Zeiterfassung = Join-Path $env:USERPROFILE ".local\bin\zeiterfassung.exe"
if (-not (Test-Path $Zeiterfassung)) {
    Write-Host "Die Installation lief durch, aber das Kommando wurde nicht gefunden."
    Write-Host "Bitte nachsehen unter: $(Join-Path $env:USERPROFILE '.local\bin')"
    exit 1
}
Write-Host "Kommando eingerichtet: $Zeiterfassung"
Write-Host ""

# -- 4. Starten ---------------------------------------------------------------
Write-Host "Fertig. Die Anwendung startet jetzt und führt durch die Einrichtung."
Write-Host ""
Start-Process -FilePath $Zeiterfassung
