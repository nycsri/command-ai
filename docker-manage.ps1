# Command-AI Docker Management Script
# Usage: .\docker-manage.ps1 [command]

param(
    [Parameter(Mandatory=$false)]
    [string]$Command = "help"
)

# Colors for output
$RED = "Red"
$GREEN = "Green"
$YELLOW = "Yellow"
$BLUE = "Blue"

function Write-ColorOutput {
    param(
        [string]$Color,
        [string]$Level,
        [string]$Message
    )
    Write-Host "[$Level] $Message" -ForegroundColor $Color
}

function Write-Info {
    param([string]$Message)
    Write-ColorOutput $BLUE "INFO" $Message
}

function Write-Success {
    param([string]$Message)
    Write-ColorOutput $GREEN "SUCCESS" $Message
}

function Write-Warning {
    param([string]$Message)
    Write-ColorOutput $YELLOW "WARNING" $Message
}

function Write-Error {
    param([string]$Message)
    Write-ColorOutput $RED "ERROR" $Message
}

function Test-Docker {
    try {
        $null = Get-Command docker -ErrorAction Stop
        $null = Get-Command docker-compose -ErrorAction Stop
    }
    catch {
        Write-Error "Docker or Docker Compose is not installed or not in PATH"
        exit 1
    }
}

function Show-Usage {
    Write-Host "Command-AI Docker Management Script" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "Usage: .\docker-manage.ps1 [-Command] <command>" -ForegroundColor White
    Write-Host ""
    Write-Host "Commands:" -ForegroundColor White
    Write-Host "  start       Start infrastructure services (Redis, Kafka, ZooKeeper)" -ForegroundColor Gray
    Write-Host "  start-full  Start all services (infrastructure + application)" -ForegroundColor Gray
    Write-Host "  stop        Stop infrastructure services" -ForegroundColor Gray
    Write-Host "  stop-full   Stop all services" -ForegroundColor Gray
    Write-Host "  restart     Restart infrastructure services" -ForegroundColor Gray
    Write-Host "  status      Show infrastructure service status" -ForegroundColor Gray
    Write-Host "  status-full Show all service status" -ForegroundColor Gray
    Write-Host "  logs        Show logs from infrastructure services" -ForegroundColor Gray
    Write-Host "  logs-full   Show logs from all services" -ForegroundColor Gray
    Write-Host "  logs-redis  Show Redis logs" -ForegroundColor Gray
    Write-Host "  logs-kafka  Show Kafka logs" -ForegroundColor Gray
    Write-Host "  clean       Remove all containers and volumes" -ForegroundColor Gray
    Write-Host "  reset       Full reset (stop, clean, start)" -ForegroundColor Gray
    Write-Host "  health      Check infrastructure service health" -ForegroundColor Gray
    Write-Host "  health-full Check all service health" -ForegroundColor Gray
    Write-Host "  help        Show this help" -ForegroundColor Gray
    Write-Host ""
    Write-Host "Examples:" -ForegroundColor White
    Write-Host "  .\docker-manage.ps1 -Command start" -ForegroundColor Gray
    Write-Host "  .\docker-manage.ps1 -Command logs-redis" -ForegroundColor Gray
    Write-Host "  .\docker-manage.ps1 -Command reset" -ForegroundColor Gray
}

function Start-Services {
    Write-Info "Starting Command-AI services..."
    & docker-compose up -d
    if ($LASTEXITCODE -eq 0) {
        Write-Success "Services started successfully"
        Show-Status
    } else {
        Write-Error "Failed to start services"
    }
}

function Stop-Services {
    Write-Info "Stopping Command-AI services..."
    & docker-compose down
    if ($LASTEXITCODE -eq 0) {
        Write-Success "Services stopped successfully"
    } else {
        Write-Error "Failed to stop services"
    }
}

function Restart-Services {
    Write-Info "Restarting Command-AI services..."
    & docker-compose restart
    if ($LASTEXITCODE -eq 0) {
        Write-Success "Services restarted successfully"
    } else {
        Write-Error "Failed to restart services"
    }
}

function Show-Status {
    Write-Info "Service Status:"
    & docker-compose ps
}

function Show-Logs {
    param([string]$Service = "")

    if ($Service) {
        Write-Info "Showing logs for $Service..."
        & docker-compose logs -f $Service
    } else {
        Write-Info "Showing logs for all services..."
        & docker-compose logs -f
    }
}

function Clear-Services {
    Write-Warning "This will remove all containers and volumes. Are you sure? (y/N)"
    $response = Read-Host
    if ($response -match "^([yY][eE][sS]|[yY])$") {
        Write-Info "Cleaning up containers and volumes..."
        & docker-compose down -v --remove-orphans
        if ($LASTEXITCODE -eq 0) {
            Write-Success "Cleanup completed"
        } else {
            Write-Error "Failed to cleanup services"
        }
    } else {
        Write-Info "Cleanup cancelled"
    }
}

function Reset-Services {
    Write-Warning "This will perform a full reset. Are you sure? (y/N)"
    $response = Read-Host
    if ($response -match "^([yY][eE][sS]|[yY])$") {
        Stop-Services
        Clear-Services
        Start-Services
    } else {
        Write-Info "Reset cancelled"
    }
}

function Start-FullServices {
    Write-Info "Starting all Command-AI services (infrastructure + application)..."
    & docker-compose -f docker-compose.full.yml up -d
    if ($LASTEXITCODE -eq 0) {
        Write-Success "All services started successfully"
        Show-FullStatus
    } else {
        Write-Error "Failed to start services"
    }
}

function Stop-FullServices {
    Write-Info "Stopping all Command-AI services..."
    & docker-compose -f docker-compose.full.yml down
    if ($LASTEXITCODE -eq 0) {
        Write-Success "All services stopped successfully"
    } else {
        Write-Error "Failed to stop services"
    }
}

function Show-FullStatus {
    Write-Info "All Service Status:"
    & docker-compose -f docker-compose.full.yml ps
}

function Show-FullLogs {
    param([string]$Service = "")

    if ($Service) {
        Write-Info "Showing logs for $Service..."
        & docker-compose -f docker-compose.full.yml logs -f $Service
    } else {
        Write-Info "Showing logs for all services..."
        & docker-compose -f docker-compose.full.yml logs -f
    }
}

function Test-FullHealth {
    Write-Info "Checking all service health..."

    # Check infrastructure services
    Test-Health

    # Check application services (simplified - would need more complex checks in real implementation)
    try {
        $apiResponse = Invoke-WebRequest -Uri "http://localhost:8080/health" -TimeoutSec 5
        if ($apiResponse.StatusCode -eq 200) {
            Write-Success "API: Healthy"
        } else {
            Write-Error "API: Unhealthy"
        }
    } catch {
        Write-Error "API: Unhealthy (service not responding)"
    }
}

# Main script logic
Test-Docker

switch ($Command) {
    "start" {
        Start-Services
    }
    "start-full" {
        Start-FullServices
    }
    "stop" {
        Stop-Services
    }
    "stop-full" {
        Stop-FullServices
    }
    "restart" {
        Restart-Services
    }
    "status" {
        Show-Status
    }
    "status-full" {
        Show-FullStatus
    }
    "logs" {
        Show-Logs
    }
    "logs-full" {
        Show-FullLogs
    }
    "logs-redis" {
        Show-Logs -Service "redis"
    }
    "logs-kafka" {
        Show-Logs -Service "kafka"
    }
    "logs-zookeeper" {
        Show-Logs -Service "zookeeper"
    }
    "logs-text" {
        Show-FullLogs -Service "text-service"
    }
    "logs-audio" {
        Show-FullLogs -Service "audio-service"
    }
    "logs-video" {
        Show-FullLogs -Service "video-service"
    }
    "logs-vision" {
        Show-FullLogs -Service "vision-service"
    }
    "logs-api" {
        Show-FullLogs -Service "api"
    }
    "clean" {
        Clear-Services
    }
    "reset" {
        Reset-Services
    }
    "health" {
        Test-Health
    }
    "health-full" {
        Test-FullHealth
    }
    "help" {
        Show-Usage
    }
    default {
        Write-Error "Unknown command: $Command"
        Write-Host ""
        Show-Usage
        exit 1
    }
}