# Repository Maintenance

How this custom copy of vLLM is maintained. Updates come in from the original
project; changes are pushed only to the fork.

## Repositories

| Remote | Repository | Pull | Push |
| --- | --- | --- | --- |
| `origin` | `ORIBData/vllm` (public fork) | Yes | Yes |
| `upstream` | `vllm-project/vllm` (original project) | Yes | **Never** |

Updates flow one way from the original project:

1. `upstream/main` → local `main` (fast-forward), then pushed to `origin/main`.
2. `main` → `lionel.dev` (selected commits, by cherry-pick).
3. `lionel.dev` → other local branches (merge).

Every change to `lionel.dev` from upstream is recorded in
[Local_Changelog.md](Local_Changelog.md).

## Branches

| Branch | Purpose | Updated by |
| --- | --- | --- |
| `main` (default) | Untouched copy of upstream `main`; source of individual updates | Fast-forward only |
| `lionel.dev` | Local build: a release base (initially `v0.34.0`) plus customizations | Own commits, cherry-picks from `main`, release merges |
| Other local branches | Work in progress, created from `lionel.dev` | Own commits, merges from `lionel.dev`, cherry-picks from `main` |
| `sync/<name>` | Temporary branch for testing an update | Fast-forwarded into `lionel.dev`, then deleted |

## Rules

1. Never push to `upstream`, and never open a pull request against it from this
   fork. The push block does not prevent pull requests, and GitHub may offer the
   original project as the default target.
2. Never commit custom work to `main`.
3. Take updates from `main` by cherry-picking selected commits. Do not run
   `git merge main` or `git pull . main` on `lionel.dev` or branches created
   from it: either brings in every unreleased change.
4. Merge into `lionel.dev`; do not rebase or force-push it.
5. The fork is public. Never commit secrets, credentials, private hostnames or
   private deployment configuration.

## Set up a new clone

The push block, `rerere` and the GitHub CLI default are local settings, so
repeat this on every clone.

```bash
git clone git@github.com:ORIBData/vllm.git
cd vllm
git remote add upstream git@github.com:vllm-project/vllm.git
git remote set-url --push upstream DISABLED
git config rerere.enabled true    # remembers conflict resolutions
git config remote.origin.gh-resolved base    # gh targets the fork
git fetch upstream --tags
git switch lionel.dev
```

## Verify the setup

```bash
git remote -v
git push --dry-run upstream lionel.dev    # must fail: 'DISABLED' ...
git push --dry-run origin lionel.dev      # must succeed
```

The `upstream` push line from `git remote -v` must show `DISABLED`.

## Daily work

```bash
git switch lionel.dev
git pull          # gets lionel.dev from the fork only
# edit and test
git add <files>
git commit
git push          # goes to the fork
```

`git pull` on `lionel.dev` does not fetch fixes from the original project. Use
the update procedures below.

## Step 1: Update `main` from upstream

```bash
git switch main
git pull --ff-only upstream main
git push origin main
git switch lionel.dev
```

If the fast-forward fails, `main` has commits that upstream does not. Inspect
them with `git log upstream/main..main` before changing anything.

## Step 2: Cherry-pick updates from `main`

1. List commits on `main` that `lionel.dev` does not have, newest first. The
   full list is long, so filter by the paths you care about.

    ```bash
    git log --cherry-pick --right-only --no-merges --oneline \
      lionel.dev...main -- vllm/v1/engine
    ```

    A commit picked with conflict changes can stay in this list. Check the
    change log too.

2. Pick on a temporary branch, oldest commit first.

    ```bash
    git switch -c sync/<name> lionel.dev
    git cherry-pick -x <older-sha> <newer-sha>    # -x records the source
    ```

3. On a conflict, resolve each file, `git add` it, check for leftover markers,
   then continue. To cancel the whole run, use `git cherry-pick --abort`.

    ```bash
    git grep -nE '^(<<<<<<<|>>>>>>>) '    # must print nothing
    git cherry-pick --continue
    ```

    Conflicts are common on a release base, often because a commit depends on
    earlier ones. If the resolution is not clear, abort and either pick the
    earlier commits first or wait for the next release.

4. Build and test (see [Build and test](#build-and-test)).

5. Add a [change log](Local_Changelog.md) entry, commit it, then promote.

    ```bash
    git add Local_Changelog.md
    git commit -m "Log update: <summary>"
    git switch lionel.dev
    git merge --ff-only sync/<name>
    git push
    git branch -d sync/<name>
    ```

### Update other local branches

Pick a fix into `lionel.dev` once, then merge it into other branches. This avoids
duplicate copies of the same commit.

```bash
git switch <branch>
git merge lionel.dev
```

To try a fix on one branch only, run `git cherry-pick -x <sha>` there.

## Mark a local version

After a tested update, tag it so it can be rebuilt or rolled back to. Name tags
`local/<base-release>-<number>`. Do not start them with `v`: the build derives
the vLLM version from tags matching `v[0-9]*`.

```bash
git switch lionel.dev
git tag -a local/v0.34.0-1 -m "<summary>"
git push origin local/v0.34.0-1
```

Never move or reuse a pushed tag. Increase the number for each new version and
restart at 1 when the base release changes.

`make release` creates and pushes this tag for you, so use the commands above
only for a version without an image.

## Release an image

`make release` checks the source, logs in, builds, smoke-tests and pushes the
image, then pushes the Git tag. `VERSION=v0.34.0-1` produces image tag
`vllm_embedding_v0.34.0-1` and Git tag `local/v0.34.0-1`. Run it on an x86_64 machine with
Docker.

1. Create a token with the narrowest access that can push:

    | Registry | Token | Push access | Pull access for Dokploy |
    | --- | --- | --- | --- |
    | GitHub (`ghcr.io`) | Personal access token (classic) | `write:packages` | `read:packages` |
    | Docker Hub (`docker.io`) | Access token | Read & Write | Read-only |

    Use separate tokens for pushing and for Dokploy.

2. Add the change log entry and commit. The release needs a clean tree.

3. Run the release and answer the prompts:

    ```bash
    make release
    ```

    | Prompt | Answer |
    | --- | --- |
    | Container registry | Enter keeps `ghcr.io`; or, for example, `docker.io` |
    | Image repository | Enter keeps `oribdata/vllm-cpu-proxy`; lowercase |
    | Image tag name | Enter keeps `vllm_embedding`; `-` tags with the version only |
    | Version | For example `v0.34.0-1` |
    | Username | Your registry user name |
    | Access token | Paste it; nothing is shown |
    | Build and push? | `y` to continue; anything else cancels |

4. To run without a terminal, for example in CI, provide every value as a
   variable. No questions are asked. `REGISTRY`, `REPOSITORY` and `TAG_PREFIX`
   (the image tag name; set it empty for the version only) default to the
   values above.

    ```bash
    export REGISTRY_USER=<registry-username>
    export REGISTRY_TOKEN      # set by the CI secret store
    make release VERSION=v0.34.0-1 \
      REGISTRY=docker.io REPOSITORY=<user>/vllm-cpu-proxy
    ```

    On a terminal, values for the version and credentials that are already set
    are not asked again. Never put the token in a tracked file or on the `make`
    command line.

    The image tag is `<tag name>_<version>`. The Git tag records only the
    version, so each release needs a new version even with another tag name.

5. Set `VLLM_IMAGE` in Dokploy to the value printed, and redeploy. To roll back,
   set it to the previous version.

The script logs out of the registry when it finishes, which also removes any
earlier stored login for that registry.

### Build machine

- Allow ample memory. With Docker limited to 7.7 GiB, 4 compile jobs ran out of
  memory (`ResourceExhausted`) and 2 jobs succeeded. The default is 8; lower it
  with `make release MAX_JOBS=4` or less.
- x86_64 and ARM64 builds share one dependency cache. After building both on one
  machine, `fatal: reference is not a tree` for `oneDNN` means the cached copy
  is stale. `docker builder prune --filter type=exec.cachemount` clears it,
  along with all other build cache mounts on that machine.
- On Apple Silicon the x86_64 image builds, but vLLM hangs at startup under
  emulation (the official vLLM image does too). Test serving on x86_64
  hardware.

## Staging deployment

### Minimum server requirements

| Resource | Minimum |
| --- | --- |
| CPU | 8 vCPU, x86_64 with AVX2 or newer |
| RAM | 16 GB |
| Storage | SSD or NVMe |

A smaller server is a temporary exception, not a new minimum. Expect slower
responses, and set `VLLM_CPU_NUM_OF_RESERVED_CPU` in the Dokploy environment to
suit the core layout shown by `lscpu`. vLLM computes on one thread per physical
core, so with two threads per core and three or fewer physical cores, use `1`.

### CPUs without AVX-512

Check with `lscpu | grep -oE 'avx2|avx512f|avx512_bf16' | sort -u`. With `avx2`
only, such as AMD EPYC 7002 (Zen 2), `bfloat16` cannot use the optimised
`oneDNN` multiplication. The log shows `Failed to create oneDNN linear,
fallback to torch linear`, and warm-up and replies are slow. This is expected.

Settings for a 6 vCPU, 16 GB EPYC 7642 server, set in the Dokploy environment:

| Setting | Value |
| --- | --- |
| `MODEL_NAME` | `Qwen/Qwen2.5-Coder-1.5B-Instruct` (Apache 2.0) |
| `DTYPE` | `bfloat16` |
| `VLLM_CPU_KVCACHE_SPACE` | `1` (37,376 tokens) |
| `VLLM_CPU_NUM_OF_RESERVED_CPU` | `1` |
| `VLLM_ENGINE_READY_TIMEOUT_S` | `3600` |
| `ENABLE_JIT_WARMUP` | `false` |
| `UPSTREAM_TIMEOUT_S` | `1800` |

Observed on that server on 2026-11-27:

- The main warm-up took about 4.5 minutes.
- The final kernel warm-up then compiled for over 12 minutes, and the container
  reached 12.9 of its 13 GiB. `ENABLE_JIT_WARMUP=false` skips this step.
- A reply of 32 tokens to a 41-token prompt took 7.9 seconds through the domain.
- `DTYPE=float32` with the 1.5B model crashed during warm-up after the container
  reached its memory limit. The error was not captured.
- The 3B model in `bfloat16` had not finished its main warm-up more than three
  minutes in. Whether it finishes was not established.

With the final warm-up off, early requests wait for kernels to compile. A request
using a new feature, such as `logprobs` or penalties, can be slow the first time.

### Connect Open WebUI

In Open WebUI, add an OpenAI connection under **Admin Panel → Settings →
Connections**:

| Field | Value |
| --- | --- |
| URL | `https://<your-domain>/v1` |
| Key | The deployment's `API_KEY` |

Automatic tool choice is enabled with the parser in `TOOL_CALL_PARSER`. Change
it when changing model family; see
[tool calling](docs/features/tool_calling.md). Small models may not produce tool
calls reliably.

Keep requests small on a CPU server:

- Open WebUI sends definitions of its built-in tools with each chat, which can
  exceed 2048 tokens on a one-line question. Edit the model under **Admin Panel →
  Settings → Models**, clear the **Builtin Tools** capability and save (checked
  with Open WebUI 0.13.5).
- Tool definitions, chat history and the reply share `MAX_MODEL_LEN` (2048
  tokens by default). Longer requests are rejected, so start new chats often or
  raise it, for example to 4096. Longer prompts take longer to process, and all
  concurrent requests share the KV cache (`VLLM_CPU_KVCACHE_SPACE`).
- Open WebUI makes extra model calls for titles, tags, follow-up suggestions and
  autocomplete. Turn them off under **Admin Panel → Settings → Interface**.

When a request is rejected, the client sees a general message. The reason is in
the container log, on the `upstream 400` line.

### Compile caches

The `triton-cache` and `compile-cache` volumes keep compiled code across
redeploys. Confirm that they fill:

```bash
cid=$(docker ps -q --filter label=com.docker.compose.service=vllm-staging)
docker exec "$cid" du -sh /root/.triton /root/.cache/vllm
```

They hold nothing that cannot be rebuilt. If start-up fails after changing the
image, delete both volumes and redeploy. Do not delete `proxy-data`.

### What is in the image

`make release` publishes one image, run as one container:

| Component | Detail |
| --- | --- |
| vLLM | Listens on `127.0.0.1:8000`, inside the container only |
| Proxy | Port `8080`: authentication, cache, audit log |
| Embedding model | `nomic-ai/nomic-embed-text-v1.5` (Apache 2.0), built into the image |
| Response cache | ChromaDB in the `proxy-data` volume |
| Audit log | Append-only, hash-chained SQLite in the `proxy-data` volume |

The language model is not in the image. It downloads into the `vllm-cache`
volume on first start. There is no separate proxy service, and Dokploy provides
Traefik.

A request is authenticated, then checked for an exact cache match (and a semantic
match if enabled), forwarded to vLLM on a miss, and recorded in the audit log.
Streamed requests are recorded but not cached. Semantic matching is off by
default because prompts with opposite meanings can score above `0.95`. With
this embedding model, SQL requests differing only in "after" or "before"
scored `0.998`, higher than some true paraphrases, so no threshold separates
them.

### Memory on 8 vCPU / 16 GB

| Use | Approximate size | Basis |
| --- | --- | --- |
| Qwen2.5-Coder-3B weights (`bfloat16`) | 5.7 GiB | 3.09 billion parameters |
| KV cache | 2 GiB | `VLLM_CPU_KVCACHE_SPACE` |
| Embedder and ChromaDB | 1.0 GiB | Measured on macOS, 200 requests up to 2048 tokens |
| vLLM processes and other overhead | About 1.5 to 2.5 GiB | Measured on ARM64 with a 0.5B model |

That measurement used 4.3 GiB of process memory in total, including model
weights, a 1 GiB KV cache setting and the proxy. It projects to about 10 to
11 GiB for the 3B model, but the 3B model and x86_64 are untested. Watch
`docker stats` on the first deployment and lower `VLLM_CPU_KVCACHE_SPACE` to `1`
if it stays above 12 GiB.

The container limit (`mem_limit: 13g`) covers all of these together. Keep
`MAX_MODEL_LEN=2048`. `--gpu-memory-utilization` is not the CPU memory control;
use `VLLM_CPU_KVCACHE_SPACE`. The cache grows with use.

Add swap on the VPS as a safety margin. Check `swapon --show` first. Regular
swapping makes inference very slow, so treat it as a sign to reduce memory use.

```bash
sudo fallocate -l 8G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab    # survives reboot
```

### Validate a deployment

Before releasing, `make config` checks the Compose file. `make release` runs
`make smoke`, which checks that vLLM starts its CLI, the proxy imports and the
embedding model loads offline. It does not serve a request.

On the VPS, after the first deployment:

```bash
lscpu | grep -oE 'avx2|avx512f' | sort -u    # at least avx2
free -h
cid=$(docker ps -q --filter label=com.docker.compose.service=vllm-staging)
docker inspect --format '{{.State.Health.Status}}' "$cid"    # healthy
```

From your machine:

```bash
export DOMAIN=<your-domain>
read -rs API_KEY && export API_KEY

# 1. No key: not routed (expect 404)
curl -s -o /dev/null -w '%{http_code}\n' "https://$DOMAIN/v1/models"

# 2. With key (expect the model list)
curl -s -H "Authorization: Bearer $API_KEY" "https://$DOMAIN/v1/models"

# 3. Run twice: X-Cache is "miss", then "exact"
curl -si "https://$DOMAIN/v1/chat/completions" \
  -H "Authorization: Bearer $API_KEY" -H 'Content-Type: application/json' \
  -d '{"model":"Qwen/Qwen2.5-Coder-3B-Instruct","temperature":0,
       "messages":[{"role":"user","content":"Reply with only the word OK."}]}'

# 4. Both calls appear in the audit log
curl -s -H "Authorization: Bearer $API_KEY" \
  "https://$DOMAIN/v1/audit-records?limit=2"
```

The second call shows `miss` again if the first reply did not finish with
`finish_reason` of `stop`.

On the VPS, verify the audit chain and save the printed hash somewhere else:

```bash
docker exec "$cid" sh -c \
  'cd /opt/proxy && LD_PRELOAD= /opt/proxy-venv/bin/python main.py verify-audit'
```

Then restart the container and repeat checks 3 and 4 to confirm that data
persists. Under realistic load, watch `docker stats`, `free -h` and
`dmesg | grep -i 'out of memory'`. Aim to keep the container below about 12 GiB.

### Back up the proxy data

The `proxy-data` volume holds the audit log and the response cache. Nothing else
backs it up, and `docker compose down -v` or deleting the volume erases it.
Backups contain prompts and replies, so protect them like the live data.

The backup stops the service while it copies the volume, so that both databases
are consistent. The service is then unavailable until the model has loaded again,
which can take several minutes. Run it at a quiet time.

On the VPS, as root, save this as `/usr/local/bin/backup-proxy-data.sh` and run
`chmod 700` on it:

```bash
#!/usr/bin/env bash
set -euo pipefail
umask 077
dir="${BACKUP_DIR:-/var/backups/vllm}"
mkdir -p "$dir"

cid="$(docker ps -aq --filter label=com.docker.compose.service=vllm-staging)"
[[ "$cid" =~ ^[0-9a-f]+$ ]] || { echo "expected one vllm-staging container" >&2; exit 1; }
volume="$(docker inspect --format '{{range .Mounts}}{{if eq .Destination "/app/data"}}{{.Name}}{{end}}{{end}}' "$cid")"
image="$(docker inspect --format '{{.Config.Image}}' "$cid")"
running="$(docker inspect --format '{{.State.Running}}' "$cid")"
file="proxy-data-$(date -u +%Y%m%dT%H%M%SZ).tar.gz"
restart() { if [ "$running" = true ]; then docker start "$cid" >/dev/null; fi; }

# Restart the service even if the copy fails.
trap restart EXIT
docker stop "$cid" >/dev/null
docker run --rm --network none --entrypoint bash \
    -v "$volume:/data:ro" -v "$dir:/backup" "$image" \
    -ec "umask 077; tar -C /data -czf '/backup/$file.partial' ."
trap - EXIT
restart

# Check the copy: unpack it and verify the audit chain.
docker run --rm --network none --entrypoint bash -v "$dir:/backup:ro" "$image" -ec "
    mkdir /tmp/check
    tar -xzf '/backup/$file.partial' -C /tmp/check
    test -s /tmp/check/audit.db
    cd /opt/proxy
    LD_PRELOAD= PROXY_DATA_DIR=/tmp/check /opt/proxy-venv/bin/python main.py verify-audit"
mv "$dir/$file.partial" "$dir/$file"
echo "backup: $dir/$file"
```

Run it once by hand. It prints the number of audit records, the latest chain
hash and the file name. A file still ending in `.partial` failed the check; do
not rely on it.

```bash
sudo /usr/local/bin/backup-proxy-data.sh
```

Then schedule it nightly with `sudo crontab -e`:

```text
15 2 * * * /usr/local/bin/backup-proxy-data.sh >> /var/log/vllm-backup.log 2>&1
```

A backup on the same server does not survive losing that server. Copy each one
elsewhere and keep the printed hash with it, for example from your machine:

```bash
scp root@<vps>:/var/backups/vllm/<file> .
```

Backups are not removed automatically. Check disk space, and delete old files
only after they are copied off the server.

### Restore the proxy data

Restoring **replaces** everything in the volume, and audit records written after
the backup are lost from the live log. Run the backup script first and keep that
file.

```bash
sudo -i
file=/var/backups/vllm/<file>
cid="$(docker ps -aq --filter label=com.docker.compose.service=vllm-staging)"
volume="$(docker inspect --format '{{range .Mounts}}{{if eq .Destination "/app/data"}}{{.Name}}{{end}}{{end}}' "$cid")"
image="$(docker inspect --format '{{.Config.Image}}' "$cid")"

docker stop "$cid"
# The archive is read in full before anything is deleted.
docker run --rm --network none --entrypoint bash \
    -v "$volume:/data" -v "$file:/backup.tar.gz:ro" "$image" -ec '
    tar -tzf /backup.tar.gz >/dev/null
    find /data -mindepth 1 -delete
    tar -xzf /backup.tar.gz -C /data'
docker start "$cid"
```

Then run the `verify-audit` command under
[Validate a deployment](#validate-a-deployment) and compare the record count and
hash with those printed for that backup.

### Embedding model settings

The model and revision are pinned in `docker/Dockerfile.cpu` and
`proxy/main.py`. It loads with the support built into `transformers`, so
`trust_remote_code` stays off.

| Setting | Default | Notes |
| --- | --- | --- |
| `EMBEDDING_PREFIX` | `clustering:` | Task prefix added to every input |
| `EMBEDDING_MAX_TOKENS` | `2048` | Longer prompts get exact matching only |
| `PROXY_THREADS` | `2` | CPU threads for the proxy; use `1` on a small server |
| `UPSTREAM_TIMEOUT_S` | `600` | Seconds to wait for a model reply |

Set these in the Dokploy environment and redeploy. `EMBEDDING_PREFIX` is not
forwarded by the Compose file, so changing it also needs a Compose edit.

Peak memory for one input on macOS was about 0.9 GiB at 512 tokens, 1.0 GiB at
2048 and 1.3 GiB at 8192, which took about 5 seconds.

To change the model, update the name and revision in both files, check the new
model's prefix and library requirements, measure similarity and memory, and
rebuild. The cache starts empty for a new model; the audit log is unaffected.

## Upgrade to a new release

This moves `lionel.dev` to a newer release base. Release tags come from
`upstream`, not from `main`, because release branches carry commits that `main`
does not have. The examples use `v0.35.0`; substitute the real tag. Use final
releases, not `rc` tags.

1. Start clean and fetch. Commit or stash any open work first.

    ```bash
    git switch lionel.dev
    git status
    git pull
    git fetch upstream --tags
    git tag --list 'v*' --sort=-v:refname | head
    ```

2. Read the release notes, looking for breaking changes, removed options and
   dependency or CUDA version changes.

3. Merge on a temporary branch.

    ```bash
    git switch -c sync/v0.35.0 lionel.dev
    git merge v0.35.0
    ```

4. If there are conflicts, resolve them as described in
   [Resolve merge conflicts](#resolve-merge-conflicts). Expect conflicts even
   without custom code, because releases carry their own cherry-picked fixes.

5. Build and test (see [Build and test](#build-and-test)).

6. When tests pass, bring the result into `lionel.dev` and push.

    ```bash
    git switch lionel.dev
    git merge --ff-only sync/v0.35.0
    git push
    git branch -d sync/v0.35.0
    ```

7. Add a [change log](Local_Changelog.md) entry, noting which earlier
   cherry-picks the release now includes, then commit and push it.

## Dependency security patches

`lionel.dev` carries dependency upgrades in upstream files (see the change log).
GitHub's Dependabot alerts describe `main` only, so they do not drop when
`lionel.dev` is patched, and they do not cover `proxy/requirements.txt`.

Audit the proxy before a release:

```bash
uv pip compile proxy/requirements.txt --python-version 3.12 \
  --python-platform x86_64-unknown-linux-gnu --no-header --no-annotate \
  -o /tmp/proxy.lock
uvx pip-audit -r /tmp/proxy.lock --no-deps --disable-pip
```

When an upgrade or cherry-pick conflicts in these files:

| File | Resolution |
| --- | --- |
| `requirements/test/*.txt`, `requirements/docs.txt` | Take the new release's file, then recompile |
| `rust/Cargo.lock` | Take the new release's file, then `cargo update -p <crate>` for crates still affected |
| Other requirement files, `pyproject.toml`, `tools/kv_connector_lock.py` | Keep the higher fixed version; drop the local change once upstream has it |

To recompile, run `pre-commit run pip-compile --all-files` and the other
`pip-compile-*` hooks. They keep existing pins, so to move one package, run the
command at the top of its lock file with `--upgrade-package <name>`.

## Resolve merge conflicts

To give up at any point before the merge is committed, run `git merge --abort`.

First, see what differs from the release you are upgrading **from**:

```bash
git diff --name-status v0.34.0 HEAD    # use the previous tag
```

### Only files you added

Use this only if every line starts with `A` and every listed file is your own.
It does not apply while `lionel.dev` carries changes to upstream files, such as
the CPU image stage and dependency patches.
It replaces the merge result with the new release, then restores your files. It
drops anything from the old release that is not in the new one.

```bash
git read-tree -u --reset v0.35.0    # the new tag
git restore --source=HEAD --staged --worktree -- \
  Repo_Maintenance.md Local_Changelog.md
# list every file you added in the command above
git diff --name-status v0.35.0      # must show only your files
git merge --continue
```

### Upstream files you changed or cherry-picked into

Do not use the commands above. Resolve each file by hand, keeping both your
change and the upstream change, then `git add` it (or `git rm` it if the
deletion is correct). Before continuing:

```bash
git diff --name-only --diff-filter=U           # must print nothing
git grep -nE '^(<<<<<<<|>>>>>>>) '             # must print nothing
git merge --continue
```

Never run `git add .` or `git add` on all conflicted files without resolving
them. Git then commits the conflict markers without complaint. A bulk
`git checkout --theirs` is also unsafe: if one file was deleted on one side, the
whole command fails and resolves nothing.

## Roll back

Deploy the previous known-good commit first. Then correct the branch without
rewriting history:

```bash
git revert <commit-sha>           # a single commit or cherry-pick
git revert -m 1 <merge-commit>    # a release merge
git push
```

After reverting a release merge, merging that release again will not restore its
changes. Revert the revert first.

## Build and test

Environment setup, following [AGENTS.md](AGENTS.md):

```bash
uv venv --python 3.14
source .venv/bin/activate
uv pip install -r requirements/lint.txt
pre-commit install
pre-commit run --all-files
```

CUDA behaviour cannot be tested on a Mac without an NVIDIA GPU. GitHub Actions
was disabled on the fork when this guide was written, so nothing tests pushes
automatically.

Staging and production build, test, deployment and promotion steps: **not yet
defined.**
