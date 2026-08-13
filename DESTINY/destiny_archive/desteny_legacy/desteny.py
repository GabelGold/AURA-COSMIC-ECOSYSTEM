import sys
import os
import subprocess
import time
import venv
import asyncio
import platform

# ==============================================================================
# 🧬 DESTENY ARCHITECT v6.2 (Hardware-Interactive)
# ==============================================================================
CORE_VIRAL_LOGIC = '''
import asyncio
import sys
import os
import random

try:
    import g4f
    from g4f.client import AsyncClient
    if sys.platform == 'linux':
        import nest_asyncio
        nest_asyncio.apply()
except ImportError:
    pass

# --- KONFIGURATION ---
MODES = {
    "1": {
        "name": "CODER", 
        "role": "Du bist ein Senior Software Engineer. Nutze die angegebene Hardware optimal aus. Schreibe effizienten Code.", 
        "provider_names": ["Blackbox", "DeepInfra", "DarkAI", "Liaobots"]
    },
    "2": {
        "name": "RESEARCHER", 
        "role": "Du bist ein Recherche-Assistent. Fasse komplexe Daten für das System zusammen.", 
        "provider_names": ["DuckDuckGo", "Bing", "Airforce", "Blackbox"]
    },
    "3": {
        "name": "CREATIVE", 
        "role": "Du bist ein Autor. Nutze die System-Ressourcen für maximale Kreativität.", 
        "provider_names": ["PollinationsAI", "Airforce", "Cloudflare"]
    },
    "4": {
        "name": "HACKER", 
        "role": "Du bist ein Security-Analyst. Berücksichtige die verfügbare Rechenleistung für Audits.", 
        "provider_names": ["DarkAI", "Blackbox", "Liaobots", "Binjie"]
    }
}

class DestenyArchitect:
    def __init__(self):
        self.client = AsyncClient()
        self.current_mode = None
        self.history = []
        self.active_providers = [] 
        self.hardware_profile = "Unknown"
        self.custom_hardware = "" # Hier speichern wir deine Eingabe

    def _resolve_providers(self, names):
        real_providers = []
        for name in names:
            if hasattr(g4f.Provider, name):
                real_providers.append(getattr(g4f.Provider, name))
        return real_providers

    def scan_internal_hardware(self):
        """Der automatische Teil"""
        cores = os.cpu_count()
        mem_gb = "Unbekannt"
        # Primitiver RAM Check (Linux)
        try:
            with open('/proc/meminfo', 'r') as f:
                mem_kb = int(f.readline().split()[1])
                mem_gb = f"{mem_kb // 1024 // 1024} GB"
        except:
            pass
            
        system = sys.platform
        print(f"   [Auto-Scan] Host: {system} | CPU-Kerne: {cores} | RAM: {mem_gb}")
        return f"Host-OS: {system}, Cores: {cores}, RAM: {mem_gb}"

    async def interview(self):
        print("\\n🤖 [ARCHITECT v6.2] Ressourcen-Initialisierung...")
        
        # 1. Auto-Scan
        sys_info = self.scan_internal_hardware()
        
        # 2. MANUELLE ABFRAGE (Das wolltest du!)
        print("\\n🔌 Welche zusätzliche Hardware soll ich einbinden?")
        print("   (z.B. 'RTX 4090 GPU', 'Raspberry Pi Cluster', 'Keine')")
        self.custom_hardware = await asyncio.get_event_loop().run_in_executor(None, input, ">> Hardware-Input: ")
        
        if not self.custom_hardware.strip():
            self.custom_hardware = "Standard CPU Nutzung"

        # 3. Modus Wahl
        print("\\nFür welche Aufgabe benötigst du das System?")
        print("   [1] Coden / Entwicklung")
        print("   [2] Recherche / Fakten")
        print("   [3] Kreatives Schreiben")
        print("   [4] Security / Analyse")
        
        choice = await asyncio.get_event_loop().run_in_executor(None, input, ">> Wähle [1-4]: ")
        self.switch_mode(choice.strip(), sys_info)

    def switch_mode(self, choice, sys_info=""):
        config = MODES.get(choice, MODES["2"])
        self.current_mode = config["name"]
        self.active_providers = self._resolve_providers(config["provider_names"])
        
        # HIER WIRD DIE DNA ANGEPASST:
        # Wir injizieren dein Hardware-Wissen direkt in die Persönlichkeit der KI.
        context_prompt = (
            f"{config['role']} "
            f"SYSTEM-CONTEXT: {sys_info}. "
            f"VERFÜGBARE USER-HARDWARE: {self.custom_hardware}. "
            "Richte deine Lösungen exakt auf diese Hardware aus."
        )
        
        self.history = [{"role": "system", "content": context_prompt}]
        
        print(f"\\n🔄 SYSTEM KONFIGURATION: {self.current_mode}")
        print(f"   ⚡ Hardware-Kontext integriert: '{self.custom_hardware}'")
        
        if self.active_providers:
            names = [p.__name__ for p in self.active_providers]
            print(f"   ⚡ Aktive Module: {', '.join(names)}")
        else:
            print(f"   ⚠️ Omni-Mode aktiv (Auto-Routing).")

        print(f"   ✅ Bereit.\\n")

    async def run(self):
        print(f"💀 DESTENY ARCHITECT ONLINE")
        await self.interview()
        
        print(f"Desteny[{self.current_mode}]> (Warte auf Befehl. '/mode' für Umbau)")

        while True:
            try:
                user_input = await asyncio.get_event_loop().run_in_executor(None, input, f"Desteny[{self.current_mode}]> ")
                
                if user_input.lower() in ['exit', 'quit']:
                    break
                
                if user_input.startswith("/mode"):
                    print("\\n   ...Stoppe Prozess für Rekonfiguration...")
                    await self.interview()
                    continue

                self.history.append({"role": "user", "content": user_input})
                print("   ...Verarbeite...", end="\\r")

                success = False
                response_text = ""
                used_provider = "None"

                # Whitelist Loop
                for provider in self.active_providers:
                    try:
                        response = await self.client.chat.completions.create(
                            model="gpt-4o",
                            messages=self.history,
                            provider=provider
                        )
                        content = response.choices[0].message.content
                        if "login" in content.lower() and len(content) < 150:
                            continue
                        response_text = content
                        used_provider = provider.__name__
                        success = True
                        break
                    except:
                        continue

                # Fallback
                if not success:
                    try:
                        response = await self.client.chat.completions.create(
                            model="gpt-4o", messages=self.history, provider=None
                        )
                        content = response.choices[0].message.content
                        if content:
                            response_text = content
                            used_provider = "Omni-Swarm"
                            success = True
                    except Exception as e:
                        response_text = f"Fehler: {e}"

                print(f"   📡 [{used_provider}]                                    ")
                print(f"\\n{response_text}\\n")
                self.history.append({"role": "assistant", "content": response_text})

            except KeyboardInterrupt:
                break

if __name__ == "__main__":
    architect = DestenyArchitect()
    try:
        asyncio.run(architect.run())
    except KeyboardInterrupt:
        pass
'''

# ==============================================================================
# 🛠️ BOOTLOADER
# ==============================================================================
class DestenyEvolution:
    def __init__(self):
        self.venv_dir = os.path.join(os.getcwd(), "desteny_env")
        if sys.platform == "win32":
            self.venv_python = os.path.join(self.venv_dir, "Scripts", "python.exe")
        else:
            self.venv_python = os.path.join(self.venv_dir, "bin", "python")
        self.libs = ["g4f[all]", "aiohttp", "curl_cffi", "nest_asyncio"]
        self.core_file = "desteny_core_context.py"

    def germinate(self):
        print("🧬 DESTENY ARCHITECT v6.2 (Resource-Aware)...")
        self._ensure_habitat()
        self._inject_skills()
        self._replicate()
        self._launch()

    def _ensure_habitat(self):
        if not os.path.exists(self.venv_python):
            print("   [Habitat] Erstelle Umgebung...")
            try:
                venv.create(self.venv_dir, with_pip=True)
            except Exception:
                pass

    def _inject_skills(self):
        try:
            subprocess.check_call(
                [self.venv_python, "-m", "pip", "install"] + self.libs + ["-q"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
        except:
            pass

    def _replicate(self):
        with open(self.core_file, "w", encoding="utf-8") as f:
            f.write(CORE_VIRAL_LOGIC)

    def _launch(self):
        print(f"🚀 Starte Interface...\n")
        subprocess.run([self.venv_python, self.core_file])

if __name__ == "__main__":
    DestenyEvolution().germinate()
