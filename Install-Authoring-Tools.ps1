$ErrorActionPreference = "Stop"
Write-Host "Installing FFmpeg and DVDStyler using Windows Package Manager..."
winget install --id Gyan.FFmpeg --exact --accept-package-agreements --accept-source-agreements
if ($LASTEXITCODE -ne 0) { Write-Warning "FFmpeg installation needs checking." }
winget install --id AlexThuering.DVDStyler --exact --accept-package-agreements --accept-source-agreements
if ($LASTEXITCODE -ne 0) { Write-Warning "DVDStyler installation needs checking." }
Write-Host "Restart USB Menu Studio and click Check. If needed, select the DVDStyler bin folder."
Read-Host "Press Enter to close"
