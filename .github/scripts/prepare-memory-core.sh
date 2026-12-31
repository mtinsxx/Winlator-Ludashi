#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

SOURCE="app/src/main/cpp/winlator/winlator_mem.c"
test -s "$SOURCE"
echo "a23f7456aff4505da42a22265bc7f8c52d90e7920bf98c18cb76da1586609b5e  $SOURCE" | sha256sum -c -

# Keep the regression test fixture compressed for now; the production source
# is tracked directly in Git and is no longer reconstructed from split chunks.
base64 -d .github/integrations/memory-core-tests-v0.2.9.part1 | gzip -dc > "$RUNNER_TEMP/memory-core-test.c"
echo "d4422a9fa0fb5bdba1749af7936e2762503392d3b8f439f5ab05772d9f51c4f9  $RUNNER_TEMP/memory-core-test.c" | sha256sum -c -

# Show the Memory Core card in the container editor (Compatibility tab).
python3 - <<'PY'
import pathlib
p = pathlib.Path("app/src/main/java/com/winlator/cmod/ui/container/ContainerEditorV2.kt")
t = p.read_bytes()
if b"MemoryCoreCard(" not in t:
    anchor = b'item(key = "compatibility-1")'
    assert t.count(anchor) == 1, "compatibility anchor not found"
    card = b's.editing?.let { c -> item(key = "compatibility-memory") { MemoryCoreCard(c) } }\n            '
    p.write_bytes(t.replace(anchor, card + anchor))
PY
