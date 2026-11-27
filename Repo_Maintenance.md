# Repository Maintenance

How this custom copy of vLLM is maintained. Updates come in from the original
project; changes are pushed only to the fork.

## Repositories

| Remote | Repository | Pull | Push |
|---|---|---|---|
| `origin` | `ORIBData/vllm` (public fork) | Yes | Yes |
| `upstream` | `vllm-project/vllm` (original project) | Yes | **Never** |

Updates flow one way from the original project:

`vllm-project/vllm` → local clone → `ORIBData/vllm`

## Branches

| Branch | Purpose | Updated by |
|---|---|---|
| `lionel.dev` | Customizations on top of a release (initially `v0.34.0`) | Own commits, release merges, cherry-picks |
| `main` | Untouched copy of upstream `main` | Fast-forward only |
| `sync/<tag>` | Temporary branch for testing an upgrade | Merged into `lionel.dev`, then deleted |

## Rules

1. Never push to `upstream`, and never open a pull request against it from this
   fork. The push block does not prevent pull requests, and GitHub may offer the
   original project as the default target.
2. Never commit custom work to `main`.
3. Never merge `main` or `upstream/main` into `lionel.dev`. It brings in
   unreleased changes.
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
one of the update procedures below.

## Upgrade to a new release

This is the normal way to receive upstream fixes. The examples use `v0.35.0`;
substitute the real tag. Use final releases, not `rc` tags.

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

7. Add a line to the [upgrade log](#upgrade-log).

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
git restore --source=HEAD --staged --worktree -- Repo_Maintenance.md
# list every file you added on the line above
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

## Apply one urgent fix

For a fix needed before the next release:

```bash
git fetch upstream
git switch lionel.dev
git cherry-pick -x <commit-sha>    # -x records the original commit
# test, then
git push
```

If it conflicts, resolve and run `git cherry-pick --continue`, or cancel with
`git cherry-pick --abort`. A fix may depend on other unreleased commits, so test
it carefully. Record it in the upgrade log and check at the next upgrade that the
release includes it.

## Keep `main` current (optional)

```bash
git fetch upstream
git switch main
git merge --ff-only upstream/main
git push origin main
git switch lionel.dev
```

If the fast-forward fails, `main` has commits that upstream does not. Inspect
them with `git log upstream/main..main` before changing anything.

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

## Upgrade log

| Date | Release or commit | Notes |
|---|---|---|
| 2026-11-27 | `v0.34.0` | `lionel.dev` established |
