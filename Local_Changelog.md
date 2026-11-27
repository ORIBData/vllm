# Local Change Log

The progression of the `lionel.dev` build. Add the newest entry at the top. The
procedures are in [Repo_Maintenance.md](Repo_Maintenance.md).

## Entry template

```markdown
## local/<base-release>-<number> (YYYY-MM-DD)

- Base release:
- `main` commit used as source:
- Cherry-picked (upstream SHA, PR, reason):
- Conflicts and how they were resolved:
- Local customizations:
- Tests run and results:
- Roll back to:
```

## Dependency security patches (2026-11-27, untagged)

- Base release: `v0.34.0`
- `main` commit used as source: none
- Cherry-picked: none
- Conflicts: none
- Local customizations (modified upstream files):
    - Proxy: `fastapi` 0.165.0 (`starlette` 1.10.0), `uvicorn` 0.54.0,
    `python-dotenv` 1.2.4
    - `setuptools` 84.1.0 or newer for CPU, XPU and build files; upper bound
    raised to below 85 in `common.txt` and `pyproject.toml`
    - `lmcache` setuptools cap overridden for the CUDA test lock
    (`kv_connectors_cuda.overrides`, `tools/kv_connector_lock.py`)
    - Test and docs locks: `tornado`, `pyasn1`, `dnspython`, `msgpack`, `wcmatch`
    - `rust/Cargo.lock`: `rustls` 0.23.46 and compatible patches for `anyhow`,
    `crossbeam-epoch`, `h2`, `parquet`, `pulldown-cmark`, `rustix`,
    `rustls-webpki`, `tokio`, `url`, `zstd`
- Not upgraded:
    - `datasets` and `fsspec` in test locks: upstream pins `datasets` because newer
    versions break its tests
    - ROCm `setuptools` and `torch`: untested stack with a deliberate upstream cap
    - No listed fix: `accelerate`, `sqlitedict`, `chromadb` (server-side flaws;
    the proxy uses it embedded)
    - `scc` (needs a new major version) and unmaintained Rust crates
- Tests run:
    - `pre-commit` on changed files: passed
    - x86_64 image: build, smoke test, `pip check` passed; `pip-audit` clean
    for the vLLM environment, three `chromadb` advisories for the proxy.
    Serving not tested (hangs under emulation, as the official image does)
    - ARM64 image, native, `Qwen2.5-0.5B-Instruct`, Dokploy Compose file behind
    a local Traefik: routing, authentication, completions, streaming, errors,
    concurrency, cache, audit log, restart and crash recovery passed; Rust
    frontend served a request
    - Not run: upstream test suites, GPU builds, the 3B model, semantic cache in
    the container
- Roll back to: `9aecf30211`

## CPU staging deployment (2026-11-27, untagged)

- Base release: `v0.34.0`
- `main` commit used as source: none
- Cherry-picked: none
- Conflicts: none
- Local customizations:
    - New: `proxy/`, `Makefile`, `Dokploy.VPS.compose.yaml`, `.env.example`; `make release` (`proxy/release.sh`),
    which asks for registry details when run on a terminal; image tags are
    `vllm_embedding_<version>` by default (`TAG_PREFIX`)
    - Modified upstream file: `docker/Dockerfile.cpu` (stage `vllm-proxy`
    appended, now the default build target)
    - Embedding model: `nomic-ai/nomic-embed-text-v1.5`, replacing
    `bge-small-en-v1.5`; `sentence-transformers` 5.7.0, `transformers` 5.24.1
- Upgrade note: because an upstream file is modified, do not use the "Only files
  you added" conflict shortcut. Keep the appended stage when resolving.
- Tests run: proxy behaviour against a stand-in model server on macOS; Compose
  validation. The image has not been built or run.
- Roll back to: `cf4b091705`

## Baseline (2026-11-27)

- Base release: `v0.34.0`
- `main` commit used as source: none
- Cherry-picked: none
- Conflicts: none
- Local customizations: maintenance documentation only
- Tests run: repository procedures rehearsed in temporary copies; vLLM was not
  built or tested
- Version tag: not yet created
