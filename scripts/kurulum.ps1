# BT Sınıf Asistanı - Kurulum ve Model İndirme Betiği
# Yeni bir bilgisayara klonladığınızda bir kez çalıştırmanız yeterlidir:
#   powershell -ExecutionPolicy Bypass -File scripts\kurulum.ps1

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "1/4 Python sanal ortamı (.venv) oluşturuluyor ve kütüphaneler kuruluyor..." -ForegroundColor Cyan
if (-not (Test-Path ".venv")) {
    python -m venv .venv
}
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\pip install -r requirements.txt
# piper-tts beraberinde cpu onnxruntime kurduğu için DirectML GPU sürümünü üste yaz
.\.venv\Scripts\pip uninstall -y onnxruntime
.\.venv\Scripts\pip install --force-reinstall --no-deps onnxruntime-directml

Write-Host "2/4 Yüz tanıma modelleri (InsightFace antelopev2) indiriliyor..." -ForegroundColor Cyan
New-Item -ItemType Directory -Force models | Out-Null
if (-not (Test-Path "models\glintr100.onnx")) {
    Invoke-WebRequest "https://github.com/deepinsight/insightface/releases/download/v0.7/antelopev2.zip" -OutFile "models\antelopev2.zip"
    Expand-Archive -Force "models\antelopev2.zip" "models\tmp"
    Get-ChildItem -Recurse "models\tmp" -Filter *.onnx | ForEach-Object { Copy-Item $_.FullName "models\" }
    Remove-Item -Recurse -Force "models\tmp", "models\antelopev2.zip"
}

Write-Host "3/4 Türkçe seslendirme (Piper TTS) ve konuşma tanıma (Vosk) modelleri indiriliyor..." -ForegroundColor Cyan
if (-not (Test-Path "models\tr_TR-ilkiz-medium.onnx")) {
    Invoke-WebRequest "https://huggingface.co/ilkeraktuna/piper-tts-tr-ilkiz-medium/resolve/main/ilkiz.onnx" -OutFile "models\tr_TR-ilkiz-medium.onnx"
    Invoke-WebRequest "https://huggingface.co/ilkeraktuna/piper-tts-tr-ilkiz-medium/resolve/main/ilkiz.onnx.json" -OutFile "models\tr_TR-ilkiz-medium.onnx.json"
}
if (-not (Test-Path "models\tr_TR-dfki-medium.onnx")) {
    Invoke-WebRequest "https://huggingface.co/rhasspy/piper-voices/resolve/main/tr/tr_TR/dfki/medium/tr_TR-dfki-medium.onnx" -OutFile "models\tr_TR-dfki-medium.onnx"
    Invoke-WebRequest "https://huggingface.co/rhasspy/piper-voices/resolve/main/tr/tr_TR/dfki/medium/tr_TR-dfki-medium.onnx.json" -OutFile "models\tr_TR-dfki-medium.onnx.json"
}
if (-not (Test-Path "models\vosk-model-small-tr-0.3")) {
    Invoke-WebRequest "https://alphacephei.com/vosk/models/vosk-model-small-tr-0.3.zip" -OutFile "models\vosk-tr.zip"
    Expand-Archive -Force "models\vosk-tr.zip" "models\"
    Remove-Item -Force "models\vosk-tr.zip"
}

Write-Host "4/4 Kurulum tamamlandı! baslat.bat ile uygulamayı çalıştırabilirsiniz." -ForegroundColor Green
