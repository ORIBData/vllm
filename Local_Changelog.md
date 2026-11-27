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

## CPU staging deployment (2026-11-27, untagged)

- Base release: `v0.34.0`
- `main` commit used as source: none
- Cherry-picked: none
- Conflicts: none
- Local customizations:
  - New: `proxy/`, `Makefile`, `Dokploy.VPS.compose.yaml`, `.env.example`; `make release` (`proxy/release.sh`),
    which asks for registry details when run on a terminal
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
