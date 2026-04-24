export DOCKER_BUILDKIT = 1

COMPOSE = docker compose -f docker-compose.full.yml

# Remove all images not used by any running container (dangling + old tagged builds)
PRUNE_IMAGES = docker image prune -a -f

# Build a single service and purge all unused images immediately
.PHONY: build build-all build-api build-video build-audio build-text build-vision build-base build-frontend build-core
build:
	$(COMPOSE) build $(filter-out $@,$(MAKECMDGOALS))
	@$(PRUNE_IMAGES)

build-all:
	$(COMPOSE) build
	@$(PRUNE_IMAGES)

build-api:
	$(COMPOSE) build api
	@$(PRUNE_IMAGES)

build-video:
	$(COMPOSE) build video-service
	@$(PRUNE_IMAGES)

build-audio:
	$(COMPOSE) build audio-service
	@$(PRUNE_IMAGES)

build-text:
	$(COMPOSE) build text-service
	@$(PRUNE_IMAGES)

build-vision:
	$(COMPOSE) build vision-service
	@$(PRUNE_IMAGES)

build-base:
	$(COMPOSE) build base
	@$(PRUNE_IMAGES)

build-frontend:
	$(COMPOSE) build frontend
	@$(PRUNE_IMAGES)

# Deploy (restart a service after build)
.PHONY: deploy-api deploy-video deploy-audio deploy-text deploy-vision deploy-frontend deploy-core
deploy-api: build-api
	docker rm -f command_ai_api || true
	$(COMPOSE) up -d api

deploy-video: build-video
	docker rm -f command_ai_video_service || true
	$(COMPOSE) up -d video-service

deploy-audio: build-audio
	docker rm -f command_ai_audio_service || true
	$(COMPOSE) up -d audio-service

deploy-text: build-text
	docker rm -f command_ai_text_service || true
	$(COMPOSE) up -d text-service

deploy-vision: build-vision
	docker rm -f command_ai_vision_service || true
	$(COMPOSE) up -d vision-service

deploy-frontend: build-frontend
	docker rm -f command_ai_frontend || true
	$(COMPOSE) up -d frontend

# Deploy api + video + frontend only (skips text/audio/vision services)
build-core:
	$(COMPOSE) build api video-service frontend
	@$(PRUNE_IMAGES)

deploy-core: build-core
	docker rm -f command_ai_api command_ai_video_service command_ai_frontend || true
	$(COMPOSE) up -d --no-deps redis zookeeper kafka ollama
	$(COMPOSE) up -d --no-deps api video-service frontend

# Start / stop stack
.PHONY: up down restart
up:
	$(COMPOSE) up -d
	@$(COMPOSE) ps

down:
	$(COMPOSE) down

restart:
	$(COMPOSE) restart

# Logs
.PHONY: logs logs-api logs-video logs-audio
logs:
	$(COMPOSE) logs -f --tail=100

logs-api:
	$(COMPOSE) logs -f --tail=100 api

logs-video:
	$(COMPOSE) logs -f --tail=100 video-service

logs-audio:
	$(COMPOSE) logs -f --tail=100 audio-service

# Cleanup targets
.PHONY: prune prune-cache prune-all
prune:
	@echo "Removing stopped containers..."
	@docker container prune -f
	@echo "Removing all unused images (dangling + old builds)..."
	@$(PRUNE_IMAGES)
	@docker system df

prune-cache:
	@echo "Pruning build cache ($(shell docker system df --format '{{.BuildCacheSize}}') used)..."
	@docker builder prune -f
	@docker system df

prune-all:
	@echo "WARNING: Removes all unused images, containers, networks, and build cache"
	@docker system prune -f --volumes
	@docker system df

# Show status
.PHONY: status ps
status ps:
	@$(COMPOSE) ps
	@echo ""
	@docker system df
