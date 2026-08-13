# Quick launcher for Natural Language OS (llama.cpp native kernel)
# cd D:\NaturalLanguageOS ; .\run_nlos.ps1

$ErrorActionPreference = "Stop"

Write-Host "=== Natural Language OS (Mistral-Native + llama.cpp) Launcher ===" -ForegroundColor Cyan

# Use project-local venv (created with python -m venv .venv)
$venvPython = ".\.venv\Scripts\python.exe"
if (Test-Path $venvPython) {
    Write-Host "Using project venv: $venvPython" -ForegroundColor Green
} else {
    Write-Host "No local .venv found - using system python (may miss llama-cpp-python)" -ForegroundColor Yellow
    $venvPython = "python"
}

# No more Ollama dependency
Write-Host "`nBooting NLOS (llama.cpp kernel + Phi-3 veto + Queue + KV-Cache + Nova + Traces)..." -ForegroundColor Green
& $venvPython boot/nlos_boot.py
