# Start Command-AI Project - Opens all services in separate terminals

$projectRoot = "C:\Users\Srika\Projects\PythonProjects\command-ai"
$venvPython = "$projectRoot\.venv\Scripts\python.exe"

# Function to start a service in a new terminal
function Start-Service {
    param(
        [string]$Title,
        [string]$Script
    )
    
    $psCommand = @"
        Set-Location "$projectRoot"
        & $venvPython $Script
        Write-Host "Press Enter to exit..."
        Read-Host
"@
    
    Start-Process powershell -ArgumentList "-NoExit", "-Command", $psCommand -WindowStyle Normal
    Write-Host "Started: $Title"
}

# Function to start main.py in a new terminal
function Start-Main {
    param(
        [string]$Title
    )
    
    $psCommand = @"
        Set-Location "$projectRoot"
        & $venvPython main.py
        Write-Host "Press Enter to exit..."
        Read-Host
"@
    
    Start-Process powershell -ArgumentList "-NoExit", "-Command", $psCommand -WindowStyle Normal
    Write-Host "Started: $Title"
}

# Clear any previous output
Clear-Host

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Starting Command-AI Project Services" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Start services with slight delays to avoid race conditions
Write-Host "Starting Text Service..." -ForegroundColor Yellow
Start-Service "Text Service" "services/text_service.py"
Start-Sleep -Milliseconds 500

Write-Host "Starting Audio Service..." -ForegroundColor Yellow
Start-Service "Audio Service" "services/audio_service.py"
Start-Sleep -Milliseconds 500

Write-Host "Starting Video Service..." -ForegroundColor Yellow
Start-Service "Video Service" "services/video_service.py"
Start-Sleep -Milliseconds 500

Write-Host "Starting Vision Service..." -ForegroundColor Yellow
Start-Service "Vision Service" "services/vision_service.py"
Start-Sleep -Milliseconds 500

Write-Host "Starting Main Application (Async orchestrator)..." -ForegroundColor Cyan
Start-Main "Main Application"

Write-Host ""
Write-Host "========================================" -ForegroundColor Green
Write-Host "All services started!" -ForegroundColor Green
Write-Host "========================================" -ForegroundColor Green
Write-Host ""
Write-Host "Services running in separate terminals:"
Write-Host "  1. Text Service (services/text_service.py)"
Write-Host "  2. Audio Service (services/audio_service.py)"
Write-Host "  3. Video Service (services/video_service.py)"
Write-Host "  4. Vision Service (services/vision_service.py)"
Write-Host "  5. Main Application (Async orchestrator - main.py)"
Write-Host ""
Write-Host "The main application now supports concurrent async requests."
Write-Host "Use 'status' to check active tasks, 'cancel <id>' to stop tasks."
Write-Host "Close each terminal window to stop individual services."
Write-Host "Press Ctrl+C in any terminal to stop that service."
