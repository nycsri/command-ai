#!/bin/bash
# Command-AI Docker Management Script
# Usage: ./docker-manage.sh [command]

set -e

COMPOSE_FILE="docker-compose.yml"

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

check_docker() {
    if ! command -v docker &> /dev/null; then
        log_error "Docker is not installed or not in PATH"
        exit 1
    fi

    if ! command -v docker-compose &> /dev/null; then
        log_error "Docker Compose is not installed or not in PATH"
        exit 1
    fi
}

show_usage() {
    echo "Command-AI Docker Management Script"
    echo ""
    echo "Usage: $0 [command]"
    echo ""
    echo "Commands:"
    echo "  start       Start all services"
    echo "  stop        Stop all services"
    echo "  restart     Restart all services"
    echo "  status      Show service status"
    echo "  logs        Show logs from all services"
    echo "  logs-redis  Show Redis logs"
    echo "  logs-kafka  Show Kafka logs"
    echo "  clean       Remove all containers and volumes"
    echo "  reset       Full reset (stop, clean, start)"
    echo "  health      Check service health"
    echo "  help        Show this help"
    echo ""
    echo "Examples:"
    echo "  $0 start"
    echo "  $0 logs-redis"
    echo "  $0 reset"
}

start_services() {
    log_info "Starting Command-AI services..."
    docker-compose -f "$COMPOSE_FILE" up -d
    log_success "Services started successfully"
    show_status
}

stop_services() {
    log_info "Stopping Command-AI services..."
    docker-compose -f "$COMPOSE_FILE" down
    log_success "Services stopped successfully"
}

restart_services() {
    log_info "Restarting Command-AI services..."
    docker-compose -f "$COMPOSE_FILE" restart
    log_success "Services restarted successfully"
}

show_status() {
    log_info "Service Status:"
    docker-compose -f "$COMPOSE_FILE" ps
}

show_logs() {
    service=""
    if [ "$1" = "redis" ]; then
        service="redis"
    elif [ "$1" = "kafka" ]; then
        service="kafka"
    elif [ "$1" = "zookeeper" ]; then
        service="zookeeper"
    fi

    if [ -n "$service" ]; then
        log_info "Showing logs for $service..."
        docker-compose -f "$COMPOSE_FILE" logs -f "$service"
    else
        log_info "Showing logs for all services..."
        docker-compose -f "$COMPOSE_FILE" logs -f
    fi
}

clean_services() {
    log_warning "This will remove all containers and volumes. Are you sure? (y/N)"
    read -r response
    if [[ "$response" =~ ^([yY][eE][sS]|[yY])$ ]]; then
        log_info "Cleaning up containers and volumes..."
        docker-compose -f "$COMPOSE_FILE" down -v --remove-orphans
        log_success "Cleanup completed"
    else
        log_info "Cleanup cancelled"
    fi
}

reset_services() {
    log_warning "This will perform a full reset. Are you sure? (y/N)"
    read -r response
    if [[ "$response" =~ ^([yY][eE][sS]|[yY])$ ]]; then
        stop_services
        clean_services
        start_services
    else
        log_info "Reset cancelled"
    fi
}

check_health() {
    log_info "Checking service health..."

    # Check Redis
    if docker-compose -f "$COMPOSE_FILE" exec -T redis redis-cli ping &> /dev/null; then
        log_success "Redis: Healthy"
    else
        log_error "Redis: Unhealthy"
    fi

    # Check Kafka
    if docker-compose -f "$COMPOSE_FILE" exec -T kafka kafka-broker-api-versions --bootstrap-server localhost:9092 &> /dev/null; then
        log_success "Kafka: Healthy"
    else
        log_error "Kafka: Unhealthy"
    fi

    # Check ZooKeeper
    if docker-compose -f "$COMPOSE_FILE" exec -T zookeeper bash -c "echo 'ruok' | nc localhost 2181" &> /dev/null; then
        log_success "ZooKeeper: Healthy"
    else
        log_error "ZooKeeper: Unhealthy"
    fi
}

# Main script logic
check_docker

case "${1:-help}" in
    start)
        start_services
        ;;
    stop)
        stop_services
        ;;
    restart)
        restart_services
        ;;
    status)
        show_status
        ;;
    logs)
        show_logs
        ;;
    logs-redis)
        show_logs redis
        ;;
    logs-kafka)
        show_logs kafka
        ;;
    logs-zookeeper)
        show_logs zookeeper
        ;;
    clean)
        clean_services
        ;;
    reset)
        reset_services
        ;;
    health)
        check_health
        ;;
    help|--help|-h)
        show_usage
        ;;
    *)
        log_error "Unknown command: $1"
        echo ""
        show_usage
        exit 1
        ;;
esac