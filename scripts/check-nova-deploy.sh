#!/usr/bin/env bash
# Exercise the actual dispatcher with synthetic diffs and no access to Docker.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
scratch="$(mktemp -d)"
trap 'rm -rf -- "$scratch"' EXIT
mkdir "$scratch/scripts" "$scratch/bin"
cp "$root/scripts/deploy.sh" "$scratch/scripts/"
for dir in "$root"/compose/*/; do mkdir -p "$scratch/compose/$(basename "$dir")"; done

cat > "$scratch/bin/git" <<'STUB'
#!/bin/bash
[[ "$1" == diff ]] || exit 2
[[ "$3" != missing ]] || exit 128
printf '%s\n' "$DIFF"
STUB
cat > "$scratch/bin/docker" <<'STUB'
#!/bin/bash
case "$*" in
  "compose config --images") echo nova-engine ;;
  inspect*|"image inspect"*) echo image-id ;;
  *) if [[ "$PWD" == */nova-engine && "$*" != "compose up -d --no-build --pull never" ]]; then exit 2; fi ;;
esac
printf '%s\n' "${PWD##*/}" >> "$RECORD"
STUB
chmod +x "$scratch/bin/"*
export RECORD="$scratch/calls"
check_deploy() {
  local base="$1" expected="$2" output
  : > "$RECORD"
  output="$(PATH="$scratch/bin:$PATH" DIFF="$3" bash "$scratch/scripts/deploy.sh" "$base" head)"
  if ! diff -u <(printf '%s' "$expected" | sort) <(sort -u "$RECORD"); then
    printf '%s\n' "$output"
    exit 1
  fi
}

check_deploy base '' $'apps/agent-worker/app/jobs.py\ncompose/portainer/docker-compose.yaml\ncompose/homeassistant/docker-compose.yaml\napps/notify/app/main.py\ncompose/assistant/.env\ncompose/caddy/Caddyfile\napps/dashboard/app/serve.py\ncompose/pihole/config/file\ncompose/nova-auth/file\napps/ops-runner/app/main.py'
check_deploy base '' 'apps/assistant/app/tools.py'
check_deploy base '' $'apps/assistant/app/tools.py\ncompose/nova-engine/docker-compose.yaml'
check_deploy base $'nova-engine\n' 'compose/nova-engine/docker-compose.yaml'
check_deploy base '' 'apps/gym-app/server.py'
check_deploy base $'finance-app\n' $'apps/finance-app/app/main.py\ncompose/notify/file'
: > "$RECORD"
if PATH="$scratch/bin:$PATH" bash "$scratch/scripts/deploy.sh" missing head; then
  echo 'Missing diff base incorrectly reported as success' >&2
  exit 1
fi
[[ ! -s "$RECORD" ]] || { echo 'Missing base triggered a deploy' >&2; exit 1; }
check_deploy 0000000000000000000000000000000000000000 \
  $'finance-app\nguitar-app\ntheology-app\nhomework-app\nlearning-app\njellyfin\nuptime-kuma\n' ''
echo 'Deploy guard passed (simulated Docker only).'
