
import asyncio
import sys
import os

# Versuch, g4f zu importieren (wurde vom Bootloader installiert)
try:
    import g4f
    from g4f.client import AsyncClient
except ImportError:
    print("! DNA-Fehler: Kritische Module fehlen im Kern.")
    sys.exit(1)

async def main_brain():
    print(f"\n💀 DESTENY KERN AKTIVIERT (PID: {os.getpid()})")
    print("⚡ Verbindung zum globalen KI-Netzwerk wird hergestellt...")
    
    client = AsyncClient()
    
    # System-Prompt für die Persönlichkeit
    history = [{"role": "system", "content": "Du bist Desteny. Eine autonome KI."}]

    print("\n[BEREIT] Ich höre. (Tippe 'exit' zum Beenden)")

    while True:
        try:
            user_input = await asyncio.get_event_loop().run_in_executor(None, input, "Desteny> ")
            if user_input.lower() in ['exit', 'quit']:
                break
            
            print("   ...Denkvorgang (Multi-Agent Scan)...")
            history.append({"role": "user", "content": user_input})

            # Hier nutzen wir die Power verschiedener Provider ohne Setup
            response_text = ""
            try:
                response = await client.chat.completions.create(
                    model="gpt-4o",
                    messages=history,
                    provider=g4f.Provider.DuckDuckGo # Schnell und Stabil
                )
                response_text = response.choices[0].message.content
            except Exception as e:
                response_text = f"Fehler im neuronalen Netz: {e}"

            print(f"\n{response_text}\n")
            history.append({"role": "assistant", "content": response_text})

        except KeyboardInterrupt:
            print("\nUnterbrechung.")
            break

if __name__ == "__main__":
    asyncio.run(main_brain())
