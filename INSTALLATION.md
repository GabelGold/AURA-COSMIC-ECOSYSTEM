# Installationsanleitung – AURA COSMIC ECOSYSTEM

**Blaupause:** 2026-08-13  
**Entwickler:** Christian Schmitt

## Systemvoraussetzungen

- Windows 10/11 oder Linux (x86_64)
- Python **3.11 oder höher** im PATH (`python --version` / `python3 --version`)
- ca. 80 MB freier Speicher für die Blaupause (ohne optionale Live-DB)
- Optional: `pip` für Destiny-GUI (`streamlit`) und NLOS-Extras (`psutil`)

**Kein Administrator** nötig, solange das Ziel im Benutzerprofil liegt.

## Windows

1. Python 3.11+ von [python.org](https://www.python.org/downloads/) installieren.
   Bei der Installation **Add python.exe to PATH** aktivieren.
2. Doppelklick auf `INSTALLER\setup.bat` **oder** in PowerShell:

   ```powershell
   Set-Location C:\Users\cschm\AURA_BLAUPAUSE_20260813\INSTALLER
   powershell -ExecutionPolicy Bypass -File .\setup.ps1
   ```

3. Zielpfad wählen. Standard: `%USERPROFILE%\AURA_ECO`
4. Prüfung:

   ```bat
   python %USERPROFILE%\AURA_ECO\TOOLS\live_check.py
   %USERPROFILE%\AURA_ECO\NOVA\start_nova.bat
   ```

## Linux

```bash
sudo apt update
sudo apt install -y python3 python3-pip
chmod +x INSTALLER/setup.sh NOVA/start_nova.sh
./INSTALLER/setup.sh
# Standardziel: $HOME/aura_eco
python3 ~/aura_eco/TOOLS/live_check.py
./~/aura_eco/NOVA/start_nova.sh
```

## Was der Installer tut

- kopiert die Blaupause nach dem Zielpfad
- prüft Python >= 3.11
- schreibt `LOGS/install.log`
- legt `CONFIG/system_config.yaml` mit dem Installationspfad an
- installiert **nicht** automatisch `psutil`/`flask` ins System
- scannt **nicht** C:–I: nach weiteren `nova.py`

Admin-Rechte nur, wenn Sie nach `C:\AURA_ECO` oder `/opt/aura_eco` installieren.

## Live-Nova nicht überschreiben

Die laufende Instanz bleibt unter:

- `C:\Users\cschm\NOVA` (aktueller modularer Baum)
- `C:\Users\cschm\AI_SYSTEM` (ältere Single-File-Instanz + Live-Memory)

Der Installer schreibt dorthin **nicht**.

## Optionale Pakete

```bat
pip install psutil requests
pip install streamlit   :: nur für DESTINY GUI
```

NLOS erwartet lokal optional Ollama/Mistral. Ohne Modell startet der Bootloader im degradierten Modus (dokumentiert).

## Persönliche Datenbank anbinden (optional)

Nicht automatisch. Nur wenn Sie das bewusst wollen:

```bat
copy /Y C:\Users\cschm\AI_SYSTEM\data\nova_memory.sqlite NOVA\data\nova_memory.sqlite
```

Die Live-Datei ist ca. 166 MB (Stand 13.08.2026).

## Fehlerbehebung

| Symptom | Maßnahme |
|---|---|
| `python` nicht gefunden | PATH prüfen, Terminal neu öffnen, `py -3 --version` testen |
| Nova startet, Dashboard tot | Port 18791 belegt? `python TOOLS\live_check.py` |
| NLOS Kernel-Fehler | Blaupause enthält restaurierte Kernel-Dateien; Live-NLOS auf D: hat 161-Byte-Stubs |
| Destiny GUI fehlt | `pip install streamlit` |
| Access Denied | Anderes Ziel im Benutzerprofil wählen |

Details: `DOCS/FEHLERANALYSE.txt`
