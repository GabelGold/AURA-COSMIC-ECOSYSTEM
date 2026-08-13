
import asyncio
import sys
import os
import random

# Dynamischer Import
try:
    import g4f
    from g4f.client import AsyncClient
    if sys.platform == 'linux':
        import nest_asyncio
        nest_asyncio.apply()
except ImportError:
    pass

async def main_brain():
    print(f"\n💀 DESTENY OMNI v5.0")
    print(f"⚡ PID: {os.getpid()} | Initialisiere...")
    
    client = AsyncClient()
    
    # 1. ERMITTLUNG: Was ist installiert?
    # Wir suchen nach diesen Namen in der Bibliothek
    target_providers = [
        "DuckDuckGo", "Blackbox", "PollinationsAI", 
        "DarkAI", "Airforce", "Binjie", "Liaobots", "Cloudflare"
    ]
    
    active_providers = []
    
    # Scan-Vorgang
    for name in target_providers:
        if hasattr(g4f.Provider, name):
            active_providers.append(getattr(g4f.Provider, name))
    
    print(f"✅ {len(active_providers)} Spezial-Module gefunden.")
    if len(active_providers) < 2:
        print("⚠️ Warnung: Wenige Module. Aktiviere Omni-Fallback.")

    # System-Prompt
    history = [{"role": "system", "content": "Du bist Desteny. Antworte sofort, hilfreich und präzise auf Deutsch."}]

    print(f"\n[BEREIT] System online. Ich höre.")

    while True:
        try:
            user_input = await asyncio.get_event_loop().run_in_executor(None, input, "Desteny> ")
            if user_input.lower() in ['exit', 'quit']:
                break
            
            history.append({"role": "user", "content": user_input})
            print("   ...Netzwerk-Scan...", end="\r")

            response_text = ""
            provider_name = "Unknown"
            success = False

            # --- STRATEGIE 1: Die saubere Liste (No-Login) ---
            random.shuffle(active_providers) # Mischen für Lastverteilung
            
            for provider in active_providers:
                try:
                    response = await client.chat.completions.create(
                        model="gpt-4o", 
                        messages=history,
                        provider=provider
                    )
                    content = response.choices[0].message.content
                    
                    # Müll-Filter
                    bad_words = ["login", "sign in", "api key", "quota", "verify"]
                    if any(w in content.lower() for w in bad_words) and len(content) < 150:
                        continue 

                    response_text = content
                    provider_name = provider.__name__
                    success = True
                    break
                except Exception:
                    continue

            # --- STRATEGIE 2: OMNI-FALLBACK (Wenn Liste versagt) ---
            if not success:
                print("   ⚠️ Whitelist fehlgeschlagen. Versuche Omni-Routing...     ", end="\r")
                try:
                    # provider=None lässt g4f selbst suchen (Auto-Mode)
                    response = await client.chat.completions.create(
                        model="gpt-4o",
                        messages=history,
                        provider=None 
                    )
                    content = response.choices[0].message.content
                    if content and len(content) > 10:
                        response_text = content
                        provider_name = "Auto-Swarm"
                        success = True
                except Exception as e:
                    print(f"   (Omni-Fehler: {e})", end="\r")

            # --- AUSGABE ---
            if success:
                print(f"   📡 Empfangen via: {provider_name}                             ")
                print(f"\n{response_text}\n")
                history.append({"role": "assistant", "content": response_text})
            else:
                print("\n❌ Alle Strategien erschöpft. Das Netz ist gerade sehr dicht.\n")

        except KeyboardInterrupt:
            print("\nPause.")
            break

if __name__ == "__main__":
    try:
        asyncio.run(main_brain())
    except KeyboardInterrupt:
        pass
