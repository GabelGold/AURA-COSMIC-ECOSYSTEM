
import asyncio
import sys
import os

# Wir versuchen den Import, fangen Fehler aber sauber ab
try:
    import g4f
    from g4f.client import AsyncClient
    # Patch für eventuelle Event-Loop Probleme unter Linux
    if sys.platform == 'linux':
        import nest_asyncio
        nest_asyncio.apply()
except ImportError:
    print("! DNA-Fehler: Kritische Module fehlen oder Import fehlgeschlagen.")
    # Wir machen weiter, vielleicht klappt der dynamische Import später
    pass

async def main_brain():
    print(f"\n💀 DESTENY KERN AKTIVIERT (PID: {os.getpid()})")
    print("⚡ Scanne verfügbare KI-Knoten (Auto-Mode)...")
    
    client = AsyncClient()
    
    # Persönlichkeit
    history = [{"role": "system", "content": "Du bist Desteny. Antworte kurz, präzise und hilfreich auf Deutsch."}]

    print("\n[BEREIT] Ich höre. (Tippe 'exit' zum Beenden)")

    while True:
        try:
            user_input = await asyncio.get_event_loop().run_in_executor(None, input, "Desteny> ")
            if user_input.lower() in ['exit', 'quit']:
                break
            
            print("   ...Denkvorgang (Suche freien Provider)...")
            history.append({"role": "user", "content": user_input})

            response_text = ""
            try:
                # FIX: Wir geben KEINEN spezifischen Provider mehr an.
                # g4f sucht sich jetzt selbst den besten funktionierenden (Bing, OpenAI-Reverse, DDG etc.)
                response = await client.chat.completions.create(
                    model="gpt-4o", 
                    messages=history
                    # provider=... HIER GELÖSCHT, damit Auto-Mode greift
                )
                
                # Antwort extrahieren
                if response and response.choices:
                    response_text = response.choices[0].message.content
                else:
                    response_text = "❌ Keine Antwort erhalten (Leeres Paket)."

            except Exception as e:
                response_text = f"⚠️ Netzwerk-Fehler: {e}"

            print(f"\n{response_text}\n")
            
            # Nur erfolgreiche Antworten ins Gedächtnis aufnehmen
            if "Fehler" not in response_text:
                history.append({"role": "assistant", "content": response_text})

        except KeyboardInterrupt:
            print("\nUnterbrechung.")
            break

if __name__ == "__main__":
    try:
        asyncio.run(main_brain())
    except KeyboardInterrupt:
        pass
