#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
bash .github/scripts/prepare-memory-core.sh
mkdir -p "$RUNNER_TEMP/mem-pagefile" "$RUNNER_TEMP/mem-status"
gcc -O2 -fPIC -shared -Wall -Wextra -o "$RUNNER_TEMP/libwinlator_mem.so" app/src/main/cpp/winlator/winlator_mem.c -ldl -lpthread
gcc -O2 -Wall -Wextra -o "$RUNNER_TEMP/test-memory-core" "$RUNNER_TEMP/memory-core-test.c"
WINLATOR_MEM_BUDGET=1 WINLATOR_MEM_PAGEFILE=1 WINLATOR_MEM_FORCE_PRESSURE=1 WINLATOR_MEM_AGING_SEC=1 WINLATOR_MEM_PAGEFILE_DIR="$RUNNER_TEMP/mem-pagefile" WINLATOR_MEM_STATUS_DIR="$RUNNER_TEMP/mem-status" LD_PRELOAD="$RUNNER_TEMP/libwinlator_mem.so" "$RUNNER_TEMP/test-memory-core"
