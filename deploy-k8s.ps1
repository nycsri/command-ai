# Command-AI Kubernetes Deployment Script for Windows

param(
    [switch]$SkipBuild,
    [switch]$SkipWait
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

# Check if kubectl is available
try {
    $null = Get-Command kubectl -ErrorAction Stop
} catch {
    Write-Error "kubectl is not installed or not in PATH"
    exit 1
}

# Check if connected to a cluster
try {
    kubectl cluster-info | Out-Null
} catch {
    Write-Error "Not connected to a Kubernetes cluster"
    exit 1
}

Write-Info "🚀 Deploying Command-AI to Kubernetes..."

# Create namespace
Write-Info "Creating namespace..."
kubectl apply -f k8s/namespace.yaml

# Create ConfigMap
Write-Info "Creating ConfigMap..."
kubectl apply -f k8s/configmap.yaml

# Create Persistent Volumes
Write-Info "Creating Persistent Volume Claims..."
kubectl apply -f k8s/persistent-volumes.yaml

# Deploy infrastructure
Write-Info "Deploying infrastructure services..."
kubectl apply -f k8s/zookeeper.yaml
kubectl apply -f k8s/kafka.yaml
kubectl apply -f k8s/redis.yaml

if (-not $SkipWait) {
    # Wait for infrastructure to be ready
    Write-Info "Waiting for infrastructure services to be ready..."
    try {
        kubectl wait --for=condition=available --timeout=300s deployment/zookeeper -n command-ai
        kubectl wait --for=condition=available --timeout=300s deployment/kafka -n command-ai
        kubectl wait --for=condition=available --timeout=300s deployment/redis -n command-ai
    } catch {
        Write-Warning "Some infrastructure services may not be ready yet"
    }
}

if (-not $SkipBuild) {
    # Build Docker images
    Write-Info "Building Docker images..."
    try {
        docker build -f Dockerfile.base -t command-ai-base:latest .
        docker build -f Dockerfile.text -t command-ai-text:latest .
        docker build -f Dockerfile.audio -t command-ai-audio:latest .
        docker build -f Dockerfile.video -t command-ai-video:latest .
        docker build -f Dockerfile.vision -t command-ai-vision:latest .
        docker build -f Dockerfile.api -t command-ai-api:latest .
    } catch {
        Write-Error "Failed to build Docker images"
        exit 1
    }
}

# Deploy application services
Write-Info "Deploying application services..."
kubectl apply -f k8s/text-service.yaml
kubectl apply -f k8s/media-services.yaml
kubectl apply -f k8s/api-service.yaml

if (-not $SkipWait) {
    # Wait for all services to be ready
    Write-Info "Waiting for all services to be ready..."
    try {
        kubectl wait --for=condition=available --timeout=300s deployment/text-service -n command-ai
        kubectl wait --for=condition=available --timeout=300s deployment/audio-service -n command-ai
        kubectl wait --for=condition=available --timeout=300s deployment/video-service -n command-ai
        kubectl wait --for=condition=available --timeout=300s deployment/vision-service -n command-ai
        kubectl wait --for=condition=available --timeout=300s deployment/command-ai-api -n command-ai
    } catch {
        Write-Warning "Some application services may not be ready yet"
    }
}

Write-Success "🎉 Command-AI deployment completed successfully!"
Write-Host ""
Write-Info "Service endpoints:"
Write-Info "API: kubectl get svc command-ai-api -n command-ai"
Write-Info "To check service status: kubectl get pods -n command-ai"
Write-Info "To view logs: kubectl logs -f deployment/command-ai-api -n command-ai"
Write-Host ""
Write-Info "To access the API locally:"
Write-Info "kubectl port-forward svc/command-ai-api 8080:8080 -n command-ai"