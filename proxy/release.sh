#!/usr/bin/env bash
# Builds, checks and pushes a versioned image, then records the Git tag.
# Run through `make release VERSION=v0.34.0-1`.
set -euo pipefail

die() { echo "release: $*" >&2; exit 1; }

: "${REGISTRY:?}" "${IMAGE:?}"
VERSION="${VERSION:-}"
GIT_TAG="local/$VERSION"
REMOTE="${GIT_REMOTE:-origin}"

# Checks run first so a mistake fails before the long build.
[[ "$VERSION" =~ ^v[0-9]+\.[0-9]+\.[0-9]+-[0-9]+$ ]] ||
    die "set VERSION=v<base-release>-<number>, for example VERSION=v0.34.0-1"
base="${VERSION%-*}"
git merge-base --is-ancestor "refs/tags/$base" HEAD 2>/dev/null ||
    die "HEAD does not contain release $base (is the tag fetched?)"
[ -z "$(git status --porcelain)" ] || die "commit your changes first"

head="$(git rev-parse HEAD)"
local_commit="$(git rev-parse -q --verify "refs/tags/$GIT_TAG^{commit}" || true)"
[ -z "$local_commit" ] || [ "$local_commit" = "$head" ] ||
    die "$GIT_TAG already marks another commit; use the next number"
remote_refs="$(git ls-remote --tags "$REMOTE" "refs/tags/$GIT_TAG*")" ||
    die "cannot read tags from $REMOTE"
if [ -n "$remote_refs" ]; then
    die "$GIT_TAG is already on $REMOTE; use the next number"
fi

[ -n "${REGISTRY_USER:-}" ] || die "export REGISTRY_USER"
[ -n "${REGISTRY_TOKEN:-}" ] || die "export REGISTRY_TOKEN (see Repo_Maintenance.md)"
docker info >/dev/null 2>&1 || die "Docker is not running"

# printf is a shell builtin, so the token never appears in the process list.
printf '%s' "$REGISTRY_TOKEN" |
    docker login "$REGISTRY" --username "$REGISTRY_USER" --password-stdin ||
    die "login to $REGISTRY failed"
trap 'docker logout "$REGISTRY" >/dev/null || true' EXIT
unset REGISTRY_TOKEN

if docker buildx imagetools inspect "$IMAGE:$VERSION" >/dev/null 2>&1; then
    die "$IMAGE:$VERSION already exists; published versions are not overwritten"
fi

"${MAKE:-make}" build smoke TAG="$VERSION" IMAGE="$IMAGE"

[ "$(git rev-parse HEAD)" = "$head" ] && [ -z "$(git status --porcelain)" ] ||
    die "the source changed during the build; nothing was pushed"

docker push "$IMAGE:$VERSION"

[ -n "$local_commit" ] ||
    git tag -a "$GIT_TAG" -m "Image $IMAGE:$VERSION" "$head"
git push "$REMOTE" "refs/tags/$GIT_TAG" ||
    die "image pushed, but the Git tag was not; run: git push $REMOTE $GIT_TAG"

echo
echo "Released $IMAGE:$VERSION from $head"
echo "Set in Dokploy: VLLM_IMAGE=$IMAGE:$VERSION"
