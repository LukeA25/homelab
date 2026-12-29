#!/usr/bin/env bash
# Run the project's checks. GitHub runs these same commands.
#   scripts/test.sh assistant   NOVA gateway and engine
#   scripts/test.sh apps        every other app, plus the deploy and backup guards
#   scripts/test.sh frontend <app>   install, type-check and build one frontend
#   scripts/test.sh browser     Home and Gym in real browsers. Needs the Playwright image.
# Nothing here contacts a live service or reads real data.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export PYTHONDONTWRITEBYTECODE=1
# A short path, because NOVA's tests open Unix sockets in it.
scratch="$(mktemp -d /tmp/t.XXXX)"
trap 'rm -rf -- "$scratch"' EXIT

# suite <folder> <requirements...> -- <tests...>
suite() {
  local dir="$1" needs=(); shift
  while [[ "$1" != -- ]]; do needs+=(--with-requirements "$1"); shift; done
  shift
  echo "==> $dir"
  (cd "$dir" && uv run --python 3.12 --no-project "${needs[@]}" --with pytest --with pytest-asyncio --with pytest-xdist --with httpx \
    python -m pytest -q -p no:cacheprovider --basetemp="$scratch/t" "$@")
}

case "${1:-}" in
  assistant) suite apps/assistant requirements.txt -- -n "${WORKERS:-auto}" tests ;;
  apps)
    suite apps/finance-app requirements.txt -- test_nova.py
    suite apps/homework-app requirements.txt -- test_nova.py
    suite apps/learning-app requirements.txt connector/requirements.txt -- tests
    DATA_DIR="$scratch/theology" suite apps/theology-app requirements.txt -- tests
    suite apps/notify requirements.txt -- test_notify.py
    suite apps/ops-runner requirements.txt -- tests
    suite apps/agent-worker requirements.txt -- tests
    suite apps/gym-app -- .
    suite scripts -- test_nova_backup.py test_homelab_backup.py
    for file in apps/gym-app/{test_scope.cjs,test_training.mjs,test_reconcile.mjs} apps/notify/test_client.cjs; do
      echo "==> $file"; node "$file"
    done
    node --test apps/learning-app/voice-ui/*.test.mjs
    bash scripts/check-nova-deploy.sh ;;
  frontend)
    cd "apps/${2:?app name required}/frontend"
    if [[ -f package-lock.json ]]; then npm ci --no-audit --no-fund; else npm install --no-audit --no-fund; fi
    npm run build ;;
  browser)
    (cd "$scratch" && npm init -y >/dev/null && npm install --no-audit --no-fund playwright@1.49.1 >/dev/null)
    export NODE_PATH="$scratch/node_modules"
    core="$scratch/node_modules/playwright-core"
    (cd apps/gym-app && node test_phone.cjs)
    cd apps/dashboard/frontend
    npm install --no-audit --no-fund >/dev/null
    npx tsc --noEmit
    npx vite build --outDir "$scratch/dist" --emptyOutDir >/dev/null
    node test_layout.mjs
    node test_capture.mjs
    node test_jobs.cjs "$scratch/dist"
    openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=nova.home.arpa -keyout "$scratch/key.pem" -out "$scratch/cert.pem" 2>/dev/null
    for engine in chromium webkit; do
      node test_visuals.mjs "$core" "$engine"
      node test_home_visuals.mjs "$core" "$engine" "$scratch/dist" "$scratch/key.pem" "$scratch/cert.pem"
    done ;;
  *) sed -n '2,7p' "$0"; exit 2 ;;
esac
