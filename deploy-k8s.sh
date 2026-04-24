#!/bin/bash

# Command-AI Kubernetes Deployment Script

set -e

echo "🚀 Deploying Command-AI to Kubernetes..."

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if kubectl is available
if ! command -v kubectl &> /dev/null; then
    log_error "kubectl is not installed or not in PATH"
    exit 1
fi

# Check if connected to a cluster
if ! kubectl cluster-info &> /dev/null; then
    log_error "Not connected to a Kubernetes cluster"
    exit 1
fi

# Create namespace
log_info "Creating namespace..."
kubectl apply -f k8s/namespace.yaml

# Create ConfigMap
log_info "Creating ConfigMap..."
kubectl apply -f k8s/configmap.yaml

# Create Persistent Volumes
log_info "Creating Persistent Volume Claims..."
kubectl apply -f k8s/persistent-volumes.yaml

# Deploy infrastructure
log_info "Deploying infrastructure services..."
kubectl apply -f k8s/zookeeper.yaml
kubectl apply -f k8s/kafka.yaml
kubectl apply -f k8s/redis.yaml

# Wait for infrastructure to be ready
log_info "Waiting for infrastructure services to be ready..."
kubectl wait --for=condition=available --timeout=300s deployment/zookeeper -n command-ai
kubectl wait --for=condition=available --timeout=300s deployment/kafka -n command-ai
kubectl wait --for=condition=available --timeout=300s deployment/redis -n command-ai

# Build and push Docker images (assuming Docker registry is available)
log_info "Building Docker images..."
docker build -f Dockerfile.base -t command-ai-base:latest .
docker build -f Dockerfile.text -t command-ai-text:latest .
docker build -f Dockerfile.audio -t command-ai-audio:latest .
docker build -f Dockerfile.video -t command-ai-video:latest .
docker build -f Dockerfile.vision -t command-ai-vision:latest .
docker build -f Dockerfile.api -t command-ai-api:latest .

# Deploy application services
log_info "Deploying application services..."
kubectl apply -f k8s/text-service.yaml
kubectl apply -f k8s/media-services.yaml
kubectl apply -f k8s/api-service.yaml

# Wait for all services to be ready
log_info "Waiting for all services to be ready..."
kubectl wait --for=condition=available --timeout=300s deployment/text-service -n command-ai
kubectl wait --for=condition=available --timeout=300s deployment/audio-service -n command-ai
kubectl wait --for=condition=available --timeout=300s deployment/video-service -n command-ai
kubectl wait --for=condition=available --timeout=300s deployment/vision-service -n command-ai
kubectl wait --for=condition=available --timeout=300s deployment/command-ai-api -n command-ai

log_success "🎉 Command-AI deployment completed successfully!"
log_info ""
log_info "Service endpoints:"
log_info "API: kubectl get svc command-ai-api -n command-ai"
log_info "To check service status: kubectl get pods -n command-ai"
log_info "To view logs: kubectl logs -f deployment/command-ai-api -n command-ai"
log_info ""
log_info "To access the API locally:"
log_info "kubectl port-forward svc/command-ai-api 8080:8080 -n command-ai"