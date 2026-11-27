# Repository Maintenance

How this custom copy of vLLM is maintained. Updates come in from the original
project; changes are pushed only to the fork.

## Repositories

| Remote | Repository | Pull | Push |
|---|---|---|---|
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
|---|---|---|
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
`v0.34.0-1` and Git tag `local/v0.34.0-1`. Run it on an x86_64 machine with
Docker.

1. Create a token with the narrowest access that can push:

    | Registry | Token | Push access | Pull access for Dokploy |
    |---|---|---|---|
    | GitHub (`ghcr.io`) | Personal access token (classic) | `write:packages` | `read:packages` |
    | Docker Hub (`docker.io`) | Access token | Read & Write | Read-only |

    Use separate tokens for pushing and for Dokploy.

2. Add the change log entry and commit. The release needs a clean tree.

3. Export the credentials. `read -rs` keeps the token off the screen and out of
   shell history. Never put it in a tracked file or on the `make` command line.

    ```bash
    export REGISTRY_USER=<registry-username>
    read -rs REGISTRY_TOKEN && export REGISTRY_TOKEN    # paste, press Enter
    ```

4. Release, then clear the token.

    ```bash
    make release VERSION=v0.34.0-1
    unset REGISTRY_TOKEN
    ```

    For another registry, add `REGISTRY` and `REPOSITORY`:

    ```bash
    make release VERSION=v0.34.0-1 \
      REGISTRY=docker.io REPOSITORY=<user>/vllm-cpu-proxy
    ```

5. Set `VLLM_IMAGE` in Dokploy to the value printed, and redeploy. To roll back,
   set it to the previous version.

The script logs out of the registry when it finishes, which also removes any
earlier stored login for that registry.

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

## Resolve merge conflicts

To give up at any point before the merge is committed, run `git merge --abort`.

First, see what differs from the release you are upgrading **from**:

```bash
git diff --name-status v0.34.0 HEAD    # use the previous tag
```

### Only files you added

Use this only if every line starts with `A` and every listed file is your own.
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
