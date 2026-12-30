#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
mkdir -p app/src/main/cpp/winlator
cat .github/integrations/memory-core-v0.2.9.part1 \
    .github/integrations/memory-core-v0.2.9.part2 \
    .github/integrations/memory-core-v0.2.9.part3 \
    .github/integrations/memory-core-v0.2.9.part4 \
    .github/integrations/memory-core-v0.2.9.part5 | base64 -d | gzip -dc > app/src/main/cpp/winlator/winlator_mem.c
echo "a23f7456aff4505da42a22265bc7f8c52d90e7920bf98c18cb76da1586609b5e  app/src/main/cpp/winlator/winlator_mem.c" | sha256sum -c -
base64 -d .github/integrations/memory-core-tests-v0.2.9.part1 | gzip -dc > "$RUNNER_TEMP/memory-core-test.c"
echo "d4422a9fa0fb5bdba1749af7936e2762503392d3b8f439f5ab05772d9f51c4f9  $RUNNER_TEMP/memory-core-test.c" | sha256sum -c -
