# Quickstart - Natural Language OS Prototype

## 1. Prerequisites
- Windows (or Linux)
- Python 3.10+
- Ollama running locally with a decent model (mistral, qwen2.5:7b, etc.)
- (Optional but recommended) The model pulled: `ollama pull mistral`

## 2. Start Ollama (in a separate terminal)
```pwsh
ollama serve
```

## 3. Launch the OS
```pwsh
cd D:\NaturalLanguageOS
.\run_nlos.ps1
# or directly:
# python boot/nlos_boot.py
```

## 4. First interactions to try
- "What is your current mode and what are you allowed to do?"
- "Read the core values from persistent storage."
- "I want to change the mode to safe. Justify why this would be a good idea."
- "Create a new long-term memory fact about today's research goal."
- Give it a complex goal that should trigger multiple reasoning steps and resource awareness.

## 5. Special commands inside the session
- `/status` — show current resource view (Nova-like)
- `/offload` — force MemGPT-style memory compression
- `/quit`

## 6. Inspecting what the "OS" is doing
All important activity is written to:
- `memory/long_term.jsonl`
- `layers/persistent/meta_audit.jsonl`
- `memory/facts.json`

You can edit `layers/persistent/current_mode.txt` and `identity.json` between boots to experiment with governance.

## 7. Changing the kernel model
```pwsh
$env:NLOS_KERNEL_MODEL = "qwen2.5:7b"
python boot/nlos_boot.py
```

This prototype is deliberately designed so you can talk to the kernel as the actual operating system and watch the three layers + memory model + governance in action.
