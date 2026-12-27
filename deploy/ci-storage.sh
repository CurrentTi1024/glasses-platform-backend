#!/usr/bin/env bash
# Isolated GitHub Actions storage fixture. Build the pinned, unmodified upstream
# MinIO source because its public container registry is no longer reliably accessible.
set -euo pipefail
umask 077

readonly DEPLOY_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
readonly COMPOSE_FILE="$DEPLOY_DIR/compose.storage.yaml"
readonly MINIO_TAG='RELEASE.2025-09-07T16-13-09Z'
readonly MINIO_COMMIT='07c3a429bfed433e49018cb0f78a52145d4bedeb'
readonly GO_VERSION='go1.24.7'

require_ci() {
  [[ "${GITHUB_ACTIONS:-}" == "true" && -n "${RUNNER_TEMP:-}" && -n "${GITHUB_ENV:-}" ]] ||
    { echo "This fixture is restricted to GitHub Actions runners." >&2; exit 1; }
}

compose() {
  docker compose -f "$COMPOSE_FILE" "$@"
}

start() {
  require_ci
  [[ "$(go version | awk '{print $3}')" == "$GO_VERSION" ]] ||
    { echo "Expected $GO_VERSION (use actions/setup-go first)." >&2; exit 1; }
  # One newly allocated directory and project even when several jobs run on a runner.
  local state
  state="$(mktemp -d "$RUNNER_TEMP/glasses-ci-storage.XXXXXXXX")"
  export GLASSES_CI_STORAGE_DIR="$state"
  export COMPOSE_PROJECT_NAME="glassesci$(openssl rand -hex 8)"
  export POSTGRES_DB=glasses POSTGRES_USER=glasses_test POSTGRES_PORT=55432
  export POSTGRES_PASSWORD="$(openssl rand -hex 18)"
  export MINIO_ACCESS_KEY="test-$(openssl rand -hex 8)"
  export MINIO_SECRET_KEY="$(openssl rand -hex 24)"
  export MINIO_ENDPOINT="http://127.0.0.1:59000"
  export MINIO_PUBLIC_ENDPOINT="$MINIO_ENDPOINT"
  export GLASSES_ALLOW_DEVELOPMENT_SMOKE=true
  export GLASSES_TEST_PG_DSN="postgresql://$POSTGRES_USER:$POSTGRES_PASSWORD@127.0.0.1:$POSTGRES_PORT/postgres"
  export DATABASE_URL="postgresql+asyncpg://$POSTGRES_USER:$POSTGRES_PASSWORD@127.0.0.1:$POSTGRES_PORT/$POSTGRES_DB"

  # Mask before starting either service; persist before any step that might fail
  # so the always() cleanup can still resolve the exact Compose project.
  echo "::add-mask::$POSTGRES_PASSWORD"
  echo "::add-mask::$MINIO_ACCESS_KEY"
  echo "::add-mask::$MINIO_SECRET_KEY"
  {
    printf '%s=%s\n' \
      GLASSES_CI_STORAGE_DIR "$GLASSES_CI_STORAGE_DIR" \
      COMPOSE_PROJECT_NAME "$COMPOSE_PROJECT_NAME" \
      POSTGRES_DB "$POSTGRES_DB" \
      POSTGRES_USER "$POSTGRES_USER" \
      POSTGRES_PORT "$POSTGRES_PORT" \
      POSTGRES_PASSWORD "$POSTGRES_PASSWORD" \
      MINIO_ACCESS_KEY "$MINIO_ACCESS_KEY" \
      MINIO_SECRET_KEY "$MINIO_SECRET_KEY" \
      MINIO_ENDPOINT "$MINIO_ENDPOINT" \
      MINIO_PUBLIC_ENDPOINT "$MINIO_PUBLIC_ENDPOINT" \
      GLASSES_ALLOW_DEVELOPMENT_SMOKE "$GLASSES_ALLOW_DEVELOPMENT_SMOKE" \
      GLASSES_TEST_PG_DSN "$GLASSES_TEST_PG_DSN" \
      DATABASE_URL "$DATABASE_URL"
  } >> "$GITHUB_ENV"

  # The public tag is convenient to fetch; the immutable commit is the trust pin.
  git init --quiet "$state/minio-source"
  git -C "$state/minio-source" remote add origin https://github.com/minio/minio.git
  git -C "$state/minio-source" fetch --quiet --depth=1 origin "refs/tags/$MINIO_TAG"
  git -C "$state/minio-source" -c advice.detachedHead=false checkout --quiet --detach 'FETCH_HEAD^{commit}'
  [[ "$(git -C "$state/minio-source" rev-parse HEAD)" == "$MINIO_COMMIT" ]] ||
    { echo "MinIO upstream tag does not match the pinned commit." >&2; exit 1; }
  echo "Building unmodified official MinIO source commit $MINIO_COMMIT with $GO_VERSION."
  mkdir -p "$state/bin" "$state/data"
  (
    cd "$state/minio-source"
    GOTOOLCHAIN=local GOWORK=off GOMAXPROCS=4 go build -p 4 -mod=readonly -trimpath -o "$state/bin/minio" .
    git diff --quiet
    git diff --cached --quiet
  )
  "$state/bin/minio" --version

  # Explicit postgres-only start prevents any MinIO registry pull.
  compose up -d --no-deps --wait --wait-timeout 120 postgres
  compose exec -T postgres pg_isready -U "$POSTGRES_USER" -d postgres

  # Keep the fixture across subsequent workflow steps; credentials are environment
  # variables, never command arguments. Logs stay private on the ephemeral runner.
  MINIO_ROOT_USER="$MINIO_ACCESS_KEY" MINIO_ROOT_PASSWORD="$MINIO_SECRET_KEY" \
  MINIO_BROWSER=off MINIO_UPDATE=off \
    nohup "$state/bin/minio" server --address 127.0.0.1:59000 \
      --console-address 127.0.0.1:59001 "$state/data" \
      </dev/null >"$state/minio.log" 2>&1 &
  local pid=$!
  printf '%s\n' "$pid" >"$state/minio.pid"
  local ready=false
  for _ in $(seq 1 60); do
    if ! kill -0 "$pid" 2>/dev/null; then
      echo "Official MinIO process exited before readiness (private log not printed)." >&2
      return 1
    fi
    if curl -fsS --max-time 3 "$MINIO_ENDPOINT/minio/health/live" >/dev/null; then
      ready=true
      break
    fi
    sleep 2
  done
  [[ "$ready" == true ]] || { echo "Official MinIO loopback readiness timed out." >&2; return 1; }
  echo "Isolated PostgreSQL and unmodified official MinIO are ready."
}

stop() {
  require_ci
  local state="${GLASSES_CI_STORAGE_DIR:-}"
  # A previous dependency/build step may have failed without ever starting storage.
  [[ -n "$state" ]] || return 0
  case "$state" in "$RUNNER_TEMP"/glasses-ci-storage.*) ;; *) echo "Refusing unexpected CI fixture directory." >&2; return 1 ;; esac
  local status=0 pid=''

  if [[ -f "$state/minio.pid" ]]; then
    read -r pid <"$state/minio.pid" || true
    # PID reuse cannot authorize signalling another process.
    if [[ "$pid" =~ ^[0-9]+$ ]] && [[ "$(readlink "/proc/$pid/exe" 2>/dev/null || true)" == "$state/bin/minio" ]]; then
      kill "$pid" 2>/dev/null || true
      for _ in $(seq 1 20); do
        [[ "$(readlink "/proc/$pid/exe" 2>/dev/null || true)" != "$state/bin/minio" ]] && break
        sleep 1
      done
      if [[ "$(readlink "/proc/$pid/exe" 2>/dev/null || true)" == "$state/bin/minio" ]]; then
        echo "MinIO did not exit inside cleanup deadline; runner will clean up." >&2
        status=1
      fi
    fi
  fi
  if [[ "${COMPOSE_PROJECT_NAME:-}" =~ ^glassesci[0-9a-f]{16}$ ]]; then
    compose down -v --remove-orphans || status=1
  else
    echo "Refusing cleanup without the dedicated CI Compose project." >&2
    status=1
  fi
  # Only the verified, newly created CI directory is disposable.
  [[ "$status" != 0 ]] || rm -rf -- "$state"
  return "$status"
}

case "${1:-}" in start) start ;; stop) stop ;; *) echo "Usage: $0 start|stop" >&2; exit 2 ;; esac
