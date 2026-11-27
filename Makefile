# Builds the CPU serving image deployed by Dokploy.VPS.compose.yaml.
# Build on an x86_64 machine with ample RAM and disk, not on the 16 GB VPS.

# Registry of choice, for example docker.io with REPOSITORY=<user>/<name>.
REGISTRY   ?= ghcr.io
REPOSITORY ?= oribdata/vllm-cpu-proxy
IMAGE      ?= $(REGISTRY)/$(REPOSITORY)
# Released image tags are $(TAG_PREFIX)_$(VERSION); leave empty for $(VERSION).
TAG_PREFIX ?= vllm_embedding
# Credentials are read from the environment only; never write them here.
export REGISTRY REPOSITORY IMAGE TAG_PREFIX VERSION

TAG     ?= $(shell git describe --always --dirty --abbrev=10 --exclude '*')
PLATFORM ?= linux/amd64
MAX_JOBS ?= 8
COMPOSE  := Dokploy.VPS.compose.yaml

# Build every x86 instruction set variant instead of detecting the build host.
ifeq ($(PLATFORM),linux/amd64)
X86_ARGS := --build-arg VLLM_CPU_X86=1
endif

.PHONY: help build smoke push release config check-clean

help:
	@echo "make release build, check, push and tag a version (asks for details)"
	@echo "make build   build $(IMAGE):$(TAG) for $(PLATFORM)"
	@echo "make smoke   check vLLM, the proxy and the embedding model in the image"
	@echo "make push    push the image (needs a clean tree and docker login)"
	@echo "make config  validate the Compose file using .env.example"

build:
	docker buildx build --file docker/Dockerfile.cpu --target vllm-proxy \
		--platform $(PLATFORM) --build-arg max_jobs=$(MAX_JOBS) $(X86_ARGS) \
		--label org.opencontainers.image.version=$(TAG) \
		--label org.opencontainers.image.revision=$$(git rev-parse HEAD) \
		--tag $(IMAGE):$(TAG) --load .

smoke:
	docker run --rm --platform $(PLATFORM) --entrypoint bash $(IMAGE):$(TAG) -ec \
		'vllm --version; cd /opt/proxy; LD_PRELOAD= HF_HOME=/opt/proxy-models HF_HUB_OFFLINE=1 /opt/proxy-venv/bin/python -c "import main, chromadb, sentence_transformers as s; s.SentenceTransformer(main.EMBEDDING_MODEL, revision=main.EMBEDDING_REVISION)"'

check-clean:
	@test -z "$$(git status --porcelain)" || { echo "Commit your changes before pushing an image."; exit 1; }

push: check-clean
	docker push $(IMAGE):$(TAG)

release:
	@MAKE="$(MAKE)" bash proxy/release.sh

config:
	docker compose --env-file .env.example -f $(COMPOSE) config --quiet
