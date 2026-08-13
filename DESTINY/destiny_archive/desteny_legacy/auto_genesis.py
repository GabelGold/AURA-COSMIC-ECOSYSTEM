import os
import subprocess
import time
import sys

# KONFIGURATION
BASE_DIR = "genesis_x"
CORE_DIR = os.path.join(BASE_DIR, "core")
PORT = "7777"

print(f"\n>>> 🚀 STARTE GENESIS AUTO-PILOT (Ziel-Port: {PORT})")

def write_file(path, content):
    try:
        with open(path, "w") as f:
            f.write(content.strip())
        print(f"✅ Geschrieben: {path}")
    except Exception as e:
        print(f"❌ Fehler beim Schreiben von {path}: {e}")
        sys.exit(1)

def run_cmd(cmd):
    print(f"🔨 Exec: {cmd}")
    try:
        subprocess.run(cmd, shell=True, check=True)
    except subprocess.CalledProcessError:
        print(f"❌ Befehl gescheitert: {cmd}")
        # Wir machen trotzdem weiter, falls es nur ums Stoppen ging

# 1. DATEIEN ÜBERSCHREIBEN (FIX)
# Dockerfile
write_file(os.path.join(CORE_DIR, "Dockerfile"), f"""
FROM python:3.11-slim
WORKDIR /app
RUN apt-get update && apt-get install -y iproute2 wireless-tools pciutils gcc python3-dev
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# ZWINGE PORT {PORT}
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "{PORT}"]
""")

# Interface
write_file(os.path.join(BASE_DIR, "interface.py"), f"""
import requests
import time
import sys

URL = "http://localhost:{PORT}"

def main():
    print(f"\\nVerbinde mit GENESIS-X auf {{URL}} ...")
    try:
        r = requests.get(f"{{URL}}/status", timeout=2)
        print(f"✅ VERBUNDEN: {{r.json()}}")
    except:
        print("❌ FEHLER: Keine Verbindung. Läuft der Container?")
        return

    print("-" * 50)
    print("Tippe Befehl (oder 'exit'):")
    while True:
        try:
            cmd = input("GENESIS > ")
            if cmd in ['exit', 'quit']: break
            r = requests.post(f"{{URL}}/action", params={{"action": cmd}})
            print(f"🤖 {{r.json()}}")
        except Exception as e:
            print(f"Error: {{e}}")
        except KeyboardInterrupt:
            break

if __name__ == "__main__":
    main()
""")

# 2. DOCKER NEUSTART (CLEAN)
print("\n>>> 🧹 Bereinige alte Container...")
run_cmd(f"cd {BASE_DIR} && sudo docker compose down")
run_cmd("sudo docker rm -f genesis_x_prime || true")

print("\n>>> 🏗️ Baue GENESIS-X neu (Rebuild)...")
run_cmd(f"cd {BASE_DIR} && sudo docker compose up -d --build")

# 3. WARTE AUF START
print("\n>>> ⏳ Warte 10 Sekunden auf Zündung...")
for i in range(10, 0, -1):
    print(f"{i}...", end=" ", flush=True)
    time.sleep(1)
print("\n")

# 4. PRÜFUNG
print(">>> 🩺 Prüfe Vitalwerte...")
try:
    result = subprocess.run(f"curl -s localhost:{PORT}/status", shell=True, capture_output=True, text=True)
    if "GENESIS-X" in result.stdout:
        print(f"\n🎉 ERFOLG! GENESIS-X LÄUFT AUF PORT {PORT}.")
        print("Starte Interface in 3 Sekunden...")
        time.sleep(3)
        os.system(f"python3 {os.path.join(BASE_DIR, 'interface.py')}")
    else:
        print(f"\n❌ FEHLER: Keine Antwort auf Port {PORT}.")
        print(f"Output: {result.stdout}")
        print("Prüfe Logs mit: sudo docker logs genesis_x_prime")
except Exception as e:
    print(f"❌ Fehler beim Check: {e}")
