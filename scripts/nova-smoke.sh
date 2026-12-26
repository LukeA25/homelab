#!/usr/bin/env bash
# No Docker, credentials, live data, or external providers required.
set -euo pipefail
cd "$(dirname "$0")/.."
bash -n scripts/deploy.sh
bash scripts/check-nova-deploy.sh
python3 scripts/test_nova_backup.py
cd apps/assistant
uv run --no-project --python 3.12 --with-requirements requirements.txt --with pytest \
  --with pytest-asyncio python -m pytest -q -p no:cacheprovider \
  tests/test_registry.py tests/test_dispatch.py tests/test_approvals.py tests/test_authsvc.py \
  tests/test_contracts.py tests/test_jobs.py tests/test_voice_work.py tests/test_migrations.py tests/test_v2.py \
  tests/test_phase_three.py tests/test_phase_four.py tests/test_phase_five.py tests/test_actions.py tests/test_calendar_service.py tests/test_local_rank.py tests/test_live.py
