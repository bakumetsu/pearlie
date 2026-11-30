#!/usr/bin/env bash
set -uo pipefail

TESTS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$TESTS/../.." && pwd)"

mp() {
  if command -v cygpath >/dev/null 2>&1; then
    cygpath -m "$1"
  else
    printf '%s\n' "$1"
  fi
}

pp() {
  if command -v cygpath >/dev/null 2>&1; then
    cygpath -u "$1"
  else
    printf '%s
' "$1"
  fi
}

PY=""
if command -v python >/dev/null 2>&1; then
  PY="python"
else
  PY="python3"
fi

ORIG_PATH="$PATH"
WORK="$(mktemp -d)"

SERVER_PID=""
PASS=0
FAIL=0

cleanup() {
  if [[ -n "$SERVER_PID" ]] && kill -0 "$SERVER_PID" 2>/dev/null; then
    kill "$SERVER_PID" 2>/dev/null
    wait "$SERVER_PID" 2>/dev/null
  fi
  rm -rf "$WORK"
}
trap cleanup EXIT

export MSYS="winsymlinks:nativestrict"

# ---- stub binaries ----------------------------------------------------------
mkdir -p "$WORK/bin"

cat > "$WORK/bin/venvpy" <<'VENV'
#!/usr/bin/env bash
if [[ "${1:-}" == "-m" && "${2:-}" == "venv" ]]; then
  DIR="$3"
  mkdir -p "$DIR/bin"
  cat > "$DIR/bin/pip" <<'PIP'
#!/usr/bin/env bash
echo "pip $*" >> "$STUB_LOG"
[[ -e "$STUB_STATE/pip_fail" ]] && exit 1
exit 0
PIP
  chmod +x "$DIR/bin/pip"
  echo "venv $DIR" >> "$STUB_LOG"
  exit 0
fi
exit 2
VENV
chmod +x "$WORK/bin/venvpy"

cat > "$WORK/bin/npm" <<'NPM'
#!/usr/bin/env bash
echo "npm $*" >> "$STUB_LOG"
if [[ "${1:-}" == "ci" ]]; then
  exit 0
elif [[ "${1:-}" == "run" && "${2:-}" == "build" ]]; then
  for i in $(seq 1 100); do echo "npm-out line $i"; done
  if [[ -e "$STUB_STATE/npm_fail" ]]; then
    exit 1
  fi
  mkdir -p dist
  echo ok > dist/index.html
  exit 0
fi
exit 2
NPM
chmod +x "$WORK/bin/npm"

cat > "$WORK/bin/dfstub" <<'DFS'
#!/usr/bin/env bash
if [[ -f "$STUB_STATE/df_avail_kb" ]]; then
  printf 'Filesystem 1024-blocks Used Available Capacity Mounted on
fake 4194304 4000000 %s 99%% /
' "$(cat "$STUB_STATE/df_avail_kb")"
  exit 0
fi
PATH="$STUB_ORIG_PATH" exec df "$@"
DFS
chmod +x "$WORK/bin/dfstub"

# fails for the status temp file only, so the build steps keep working
cat > "$WORK/bin/mktemp_nospace" <<'MKT'
#!/usr/bin/env bash
case "$*" in
  *update-status.json*) echo "mktemp: No space left on device" >&2; exit 1 ;;
esac
PATH="$STUB_ORIG_PATH" exec mktemp "$@"
MKT
chmod +x "$WORK/bin/mktemp_nospace"

# ---- helpers ----------------------------------------------------------------

ok() {
  printf 'PASS %s\n' "$1"
  PASS=$(( PASS + 1 ))
}

bad() {
  printf 'FAIL %s: %s\n' "$1" "$2"
  FAIL=$(( FAIL + 1 ))
}

check() {
  local name="$1"
  shift
  if "$@" >/dev/null 2>&1; then
    ok "$name"
  else
    bad "$name" "command failed: $*"
  fi
}

finish() {
  printf '%s passed, %s failed\n' "$PASS" "$FAIL"
  if (( FAIL > 0 )); then
    exit 1
  fi
}

use_stubs() {
  local mode="$1"
  if [[ "$mode" == "full" ]]; then
    PATH="$(pp "$TESTS/stubs"):$ORIG_PATH"
    export PATH
  elif [[ "$mode" == "real" ]]; then
    if [[ ! -d "$WORK/stubs-real" ]]; then
      mkdir -p "$WORK/stubs-real"
      cp "$TESTS/stubs/flock" "$WORK/stubs-real/flock"
      cp "$TESTS/stubs/systemctl" "$WORK/stubs-real/systemctl"
      chmod +x "$WORK/stubs-real/flock" "$WORK/stubs-real/systemctl"
    fi
    PATH="$WORK/stubs-real:$ORIG_PATH"
    export PATH
  fi
}

symlinks_work() {
  local saved_path="$PATH"
  PATH="$ORIG_PATH"
  ln -s x "$WORK/lt.probe"
  local rc=$?
  rm -f "$WORK/lt.probe"
  PATH="$saved_path"
  return "$rc"
}

# ---- case lifecycle ---------------------------------------------------------

new_case() {
  local name="$1"
  CASE="$WORK/$name"
  ROOT="$CASE/root"
  FIX="$CASE/fix"
  STATE="$CASE/state"
  mkdir -p "$ROOT/data" "$FIX" "$STATE"

  # stop previous server
  if [[ -n "$SERVER_PID" ]] && kill -0 "$SERVER_PID" 2>/dev/null; then
    kill "$SERVER_PID" 2>/dev/null
    wait "$SERVER_PID" 2>/dev/null
  fi
  SERVER_PID=""

  # pick free port
  local port_py
  port_py="$("$PY" -c 'import socket; s=socket.socket(); s.bind(("",0)); print(s.getsockname()[1]); s.close()')"
  PORT="$port_py"

  # start fixture server
  "$PY" "$(mp "$TESTS/fixture_server.py")" \
    --port "$PORT" \
    --fixtures "$(mp "$FIX")" \
    --root "$(mp "$ROOT")" \
    --state "$(mp "$STATE")" >/dev/null 2>&1 &
  SERVER_PID=$!

  # poll up to 5 s
  local i=0
  while (( i < 50 )); do
    if curl -s -o /dev/null "http://127.0.0.1:${PORT}/x"; then
      break
    fi
    sleep 0.1
    i=$(( i + 1 ))
  done

  # exports
  export PEARLIE_ROOT="$(mp "$ROOT")"
  export PEARLIE_UPDATE_API_BASE="http://127.0.0.1:${PORT}/gh"
  export PEARLIE_UPDATE_DOWNLOAD_BASE="http://127.0.0.1:${PORT}/dl"
  export PEARLIE_JSON_PY="$PY"
  export PEARLIE_VENV_PY="$(mp "$WORK/bin/venvpy")"
  export PEARLIE_NPM="$(mp "$WORK/bin/npm")"
  export PEARLIE_LOCK="$(mp "$CASE/lock")"
  export PEARLIE_BIN="$(mp "$CASE/nobin")"
  export PEARLIE_SKIP_SWAP=1
  export PEARLIE_HEALTH_TIMEOUT=3
  export STUB_LOG="$CASE/stub.log"
  touch "$STUB_LOG"
  export STUB_STATE="$STATE"
  export STUB_ORIG_PATH="$ORIG_PATH"

  printf 'port=%s
min_free_mb=1
' "$PORT" > "$ROOT/update.conf"
  export PEARLIE_DF="$(mp "$WORK/bin/dfstub")"

  if [[ "${MODE_REAL:-0}" == "1" ]]; then
    use_stubs real
  else
    use_stubs full
  fi
}

# ---- fixtures ----------------------------------------------------------------

seed_install() {
  local version="$1"
  local commit="${2:-}"
  local channel="${3:-main}"

  local dir="$ROOT/releases/seed/app"
  mkdir -p "$dir"

  if [[ -n "$commit" ]]; then
    printf '{"version":"%s","channel":"%s","commit":"%s","built_at":"x"}\n' \
      "$version" "$channel" "$commit" > "$dir/VERSION.json"
  else
    printf '{"version":"%s","channel":"%s","commit":null,"built_at":"x"}\n' \
      "$version" "$channel" > "$dir/VERSION.json"
  fi

  ln -sfn "$(mp "$ROOT/releases/seed")" "$ROOT/current"
  : > "$STUB_LOG"

  printf 'SECRET=hunter2\n' > "$ROOT/.env"
  printf 'db-old\n' > "$ROOT/data/pearlie.db"
  printf 'x\n' > "$ROOT/data/extra.bin"
}

state_hash() {
  (cd "$ROOT" && { printf '%s\n' .env; find data -type f | sort; } | xargs sha256sum) | sha256sum
}

add_main_release() {
  local version="$1" sha="$2"
  shift 2
  local tag="v${version}"

  mkdir -p "$FIX/gh/releases" "$FIX/gh/commits"
  printf '{"tag_name":"%s"}\n' "$tag" > "$FIX/gh/releases/latest"
  printf '{"sha":"%s"}\n' "$sha" > "$FIX/gh/commits/${tag}"

  local dest="$FIX/dl/tar.gz/refs/tags/${tag}"
  mkdir -p "$(dirname "$dest")"

  PYTHONPATH="$(mp "$TESTS")" "$PY" -c '
import sys
from pathlib import Path
from mkfixture import make_tarball
dest = Path(sys.argv[1])
version = sys.argv[2]
repo = Path(sys.argv[3])
sha = sys.argv[4]
extra = []
for a in sys.argv[5:]:
    parts = a.split(":", 2)
    if len(parts) == 3:
        extra.append((parts[0], parts[1], parts[2]))
make_tarball(dest, "pearlie-" + version, version, repo, extra, commit=sha)
' "$dest" "$version" "$(mp "$REPO")" "$sha" "$@"
}

add_dev_release() {
  local sha="$1"

  mkdir -p "$FIX/gh/commits"
  printf '{"sha":"%s"}\n' "$sha" > "$FIX/gh/commits/dev"

  local dest="$FIX/dl/tar.gz/${sha}"
  mkdir -p "$(dirname "$dest")"

  PYTHONPATH="$(mp "$TESTS")" "$PY" -c '
import sys
from pathlib import Path
from mkfixture import make_tarball
dest = Path(sys.argv[1])
repo = Path(sys.argv[2])
make_tarball(dest, "pearlie-0.1.0", "0.1.0", repo, commit=sys.argv[3])
' "$dest" "$(mp "$REPO")" "$sha"
}

# ---- test helpers ------------------------------------------------------------

run_update() {
  bash "$REPO/deploy/pearlie-update.sh" "$@" > "$CASE/out" 2>&1
  RC=$?
}

status_get() {
  "$PY" -c '
import json, sys
try:
    with open(sys.argv[1]) as f:
        d = json.load(f)
    print(d.get(sys.argv[2], ""))
except FileNotFoundError:
    pass
' "$ROOT/update-status.json" "$1"
}

stub_calls() {
  local n
  n="$(grep -c -- "$1" "$STUB_LOG" 2>/dev/null)" || n=0
  printf '%s\n' "$n"
}

no_bad_args() {
  local name="$1"
  if grep -q -- '^BAD' "$STUB_LOG" 2>/dev/null; then
    bad "$name" "bad args in stub log"
  else
    ok "$name"
  fi
}

release_dirs() {
  local n=0
  local entry
  for entry in "$ROOT/releases"/*; do
    [[ -e "$entry" ]] || continue
    [[ "$(basename "$entry")" == "seed" ]] && continue
    n=$(( n + 1 ))
  done
  printf '%s\n' "$n"
}

current_target() {
  readlink "$ROOT/current"
}

SHA_A=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
SHA_B=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb

expect() {
  local name="$1" actual="$2" expected="$3"
  if [ "$actual" = "$expected" ]; then
    ok "$name"
  else
    bad "$name" "got $actual want $expected"
  fi
}

case_nothing_newer() {
  new_case nothing_newer
  seed_install 1.0.0
  add_main_release 1.0.0 "$SHA_A"
  run_update
  expect "nothing_newer: RC" "$RC" 0
  expect "nothing_newer: state" "$(status_get state)" current
  expect "nothing_newer: release_dirs" "$(release_dirs)" 0
  expect "nothing_newer: stub_calls systemctl" "$(stub_calls systemctl)" 0
  no_bad_args "nothing_newer: stub args"
}

case_release_pick() {
  new_case pick_stale_release
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  printf '{"tag_name":"v0.1.0"}' > "$FIX/gh/releases/latest"
  printf '[{"name":"v0.1.0"},{"name":"v1.1.0"},{"name":"junk"}]' > "$FIX/gh/tags"
  run_update
  expect "pick_stale_release: RC" "$RC" 0
  expect "pick_stale_release: state" "$(status_get state)" done
  grep -q '"version":"1.1.0"' "$(current_target)/app/VERSION.json" && ok "pick_stale_release: version" || bad "pick_stale_release: version" "not 1.1.0"

  new_case pick_equal
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  printf '[{"name":"v1.1.0"},{"name":"v1.0.0"}]' > "$FIX/gh/tags"
  run_update
  expect "pick_equal: RC" "$RC" 0
  expect "pick_equal: state" "$(status_get state)" done
  grep -q '"version":"1.1.0"' "$(current_target)/app/VERSION.json" && ok "pick_equal: version" || bad "pick_equal: version" "not 1.1.0"

  new_case pick_tags_only
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  rm -f "$FIX/gh/releases/latest"
  printf '[{"name":"v1.1.0"}]' > "$FIX/gh/tags"
  run_update
  expect "pick_tags_only: RC" "$RC" 0
  expect "pick_tags_only: state" "$(status_get state)" done
  grep -q '"version":"1.1.0"' "$(current_target)/app/VERSION.json" && ok "pick_tags_only: version" || bad "pick_tags_only: version" "not 1.1.0"

  no_bad_args "release_pick: stub args"
}

case_check() {
  new_case check
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  run_update --check
  expect "check: RC" "$RC" 10
  if [ ! -f "$ROOT/update-status.json" ]; then
    ok "check: no status file"
  else
    bad "check: no status file" "file present"
  fi
  expect "check: release_dirs" "$(release_dirs)" 0
  no_bad_args "check: stub args"
}

case_success() {
  new_case success
  seed_install 1.0.0
  local H
  H=$(state_hash)
  add_main_release 1.1.0 "$SHA_B"
  run_update
  expect "success: RC" "$RC" 0
  expect "success: state" "$(status_get state)" done
  expect "success: step" "$(status_get step)" health
  expect "success: release_dirs" "$(release_dirs)" 1
  local T
  T=$(current_target)
  case "$T" in
    *bbbbbbb*) ok "success: target contains bbbbbb" ;;
    *) bad "success: target contains bbbbbb" "got $T" ;;
  esac
  if [ -f "$T/app/VERSION.json" ]; then
    ok "success: VERSION.json exists"
  else
    bad "success: VERSION.json exists" "missing"
  fi
  if grep -q '1\.1\.0' "$T/app/VERSION.json"; then
    ok "success: VERSION.json has 1.1.0"
  else
    bad "success: VERSION.json has 1.1.0" "missing"
  fi
  if [ -f "$T/app/frontend/dist/index.html" ]; then
    ok "success: frontend dist"
  else
    bad "success: frontend dist" "missing"
  fi
  expect "success: pip require-hashes" "$(grep -c 'pip install --require-hashes -r' "$STUB_LOG")" 1
  expect "success: pip no-deps" "$(grep -c 'pip install --no-deps' "$STUB_LOG")" 1
  if grep -q 'npm ci' "$STUB_LOG"; then
    ok "success: npm ci"
  else
    bad "success: npm ci" "missing"
  fi
  expect "success: log keeps 30 npm lines" "$(grep -c 'npm-out line' "$ROOT/update.log")" 30
  if grep -q 'npm run build' "$STUB_LOG"; then
    ok "success: npm run build"
  else
    bad "success: npm run build" "missing"
  fi
  local stop_ln start_ln
  stop_ln=$(grep -n 'systemctl stop pearlie' "$STUB_LOG" | head -1 | cut -d: -f1)
  start_ln=$(grep -n 'systemctl start pearlie' "$STUB_LOG" | head -1 | cut -d: -f1)
  if [ -n "$stop_ln" ] && [ -n "$start_ln" ] && [ "$stop_ln" -lt "$start_ln" ]; then
    ok "success: systemctl order"
  else
    bad "success: systemctl order" "stop=$stop_ln start=$start_ln"
  fi
  expect "success: state_hash" "$(state_hash)" "$H"
  if [ -d "$ROOT/backups" ]; then
    ok "success: backup dir exists"
  else
    bad "success: backup dir exists" "missing"
  fi
  local bd
  bd=$(ls -1d "$ROOT"/backups/*/ 2>/dev/null | tail -1)
  if [ -f "${bd}pearlie.db" ]; then
    ok "success: backup pearlie.db"
  else
    bad "success: backup pearlie.db" "missing"
  fi
  if [ -f "${bd}.env" ]; then
    ok "success: backup .env"
  else
    bad "success: backup .env" "missing"
  fi
  local R
  if [ -L "$ROOT/current" ]; then
    R="$ROOT/current/app"
  else
    R="$T/app"
  fi
  local ver_out
  ver_out=$(PYTHONPATH="$(mp "$REPO/backend")" "$PY" -c 'import sys;from pathlib import Path;from app.update.version import current_version as c;i=c(roots=(Path(sys.argv[1]),));print(i.version)' "$(mp "$R")")
  expect "success: version proof" "$ver_out" "1.1.0"
  no_bad_args "success: stub args"
}

case_build_fail() {
  new_case bf_pip
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  touch "$STATE/pip_fail"
  local H
  H=$(state_hash)
  run_update
  expect "bf_pip: RC" "$RC" 1
  expect "bf_pip: state" "$(status_get state)" failed
  expect "bf_pip: step" "$(status_get step)" build
  expect "bf_pip: release_dirs" "$(release_dirs)" 0
  case "$(current_target)" in
    *releases/seed*) ok "bf_pip: target is seed" ;;
    *) bad "bf_pip: target is seed" "not seed" ;;
  esac
  expect "bf_pip: stub_calls systemctl" "$(stub_calls systemctl)" 0
  expect "bf_pip: state_hash" "$(state_hash)" "$H"
  no_bad_args "bf_pip: stub args"

  new_case bf_npm
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  touch "$STATE/npm_fail"
  H=$(state_hash)
  run_update
  expect "bf_npm: RC" "$RC" 1
  expect "bf_npm: state" "$(status_get state)" failed
  expect "bf_npm: step" "$(status_get step)" build
  expect "bf_npm: release_dirs" "$(release_dirs)" 0
  case "$(current_target)" in
    *releases/seed*) ok "bf_npm: target is seed" ;;
    *) bad "bf_npm: target is seed" "not seed" ;;
  esac
  expect "bf_npm: stub_calls systemctl" "$(stub_calls systemctl)" 0
  expect "bf_npm: state_hash" "$(state_hash)" "$H"
  check "bf_npm: log has trim note" grep -q 'npm output trimmed to last 80 lines' "$ROOT/update.log"
  check "bf_npm: log keeps last line" grep -qx 'npm-out line 100' "$ROOT/update.log"
  expect "bf_npm: log keeps 80 lines" "$(grep -c 'npm-out line' "$ROOT/update.log")" 80
  no_bad_args "bf_npm: stub args"
}

case_bad_health() {
  new_case bad_health
  seed_install 1.0.0
  local H
  H=$(state_hash)
  add_main_release 1.1.0 "$SHA_B"
  printf '1.1.0\n' > "$STATE/bad_versions"
  touch "$STATE/corrupt_db_on_start"
  run_update
  expect "bad_health: RC" "$RC" 1
  expect "bad_health: state" "$(status_get state)" rolled_back
  case "$(current_target)" in
    *releases/seed*) ok "bad_health: target is seed" ;;
    *) bad "bad_health: target is seed" "not seed" ;;
  esac
  expect "bad_health: state_hash" "$(state_hash)" "$H"
  expect "bad_health: db content" "$(cat "$ROOT/data/pearlie.db")" "db-old"
  expect "bad_health: stub_calls systemctl stop" "$(stub_calls 'systemctl stop')" 2
  expect "bad_health: stub_calls systemctl start" "$(stub_calls 'systemctl start')" 2
  no_bad_args "bad_health: stub args"
}

case_lock() {
  new_case lock
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  mkdir "$PEARLIE_LOCK.stub.d"
  printf 'SENTINEL' > "$ROOT/update-status.json"
  run_update
  expect "lock: RC" "$RC" 11
  expect "lock: status content" "$(cat "$ROOT/update-status.json")" "SENTINEL"
  expect "lock: release_dirs" "$(release_dirs)" 0
  expect "lock: stub_calls systemctl" "$(stub_calls systemctl)" 0
  no_bad_args "lock: stub args"
}

case_malicious() {
  local line name extra H
  while IFS='|' read -r name extra; do
    new_case "mal_$name"
    seed_install 1.0.0
    H=$(state_hash)
    add_main_release 1.1.0 "$SHA_B" "$extra"
    run_update
    expect "malicious $name: RC" "$RC" 1
    expect "malicious $name: state" "$(status_get state)" failed
    expect "malicious $name: release_dirs" "$(release_dirs)" 0
    case "$(current_target)" in
      *releases/seed*) ok "malicious $name: target is seed" ;;
      *) bad "malicious $name: target is seed" "not seed" ;;
    esac
    if [ ! -e "$CASE/evil" ]; then
      ok "malicious $name: no evil file"
    else
      bad "malicious $name: no evil file" "exists"
    fi
    expect "malicious $name: stub_calls systemctl" "$(stub_calls systemctl)" 0
    expect "malicious $name: state_hash" "$(state_hash)" "$H"
    no_bad_args "malicious $name: stub args"
  done <<< "abs|file:/abs-evil:x
dotdot|file:../evil:x
symlink|symlink:pearlie-1.1.0/link:/etc/passwd
twotop|file:other/x:x
incomplete|omit:frontend/package.json:"
}

case_aborted() {
  new_case aborted
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  touch "$STATE/kill_on_stop"
  run_update
  if [ "$RC" -ne 0 ]; then
    ok "aborted: RC not 0"
  else
    bad "aborted: RC not 0" "RC=0"
  fi
  expect "aborted: state" "$(status_get state)" failed
  local err
  err=$(status_get error)
  case "$err" in
    *aborted*) ok "aborted: error contains aborted" ;;
    *) bad "aborted: error contains aborted" "got: $err" ;;
  esac
  if [ ! -d "$ROOT/staging" ]; then
    ok "aborted: no staging"
  else
    bad "aborted: no staging" "exists"
  fi
  no_bad_args "aborted: stub args"
}

case_dev() {
  new_case dev
  seed_install 1.0.0-dev+aaaaaaa "$SHA_A" dev
  add_dev_release "$SHA_B"
  run_update --channel dev
  expect "dev: RC" "$RC" 0
  expect "dev: state" "$(status_get state)" done
  local T
  T=$(current_target)
  if grep -q '"version":"0\.1\.0-dev"' "$T/app/VERSION.json"; then
    ok "dev: version in VERSION.json"
  else
    bad "dev: version in VERSION.json" "missing"
  fi
  if grep -q '"channel":"dev"' "$T/app/VERSION.json"; then
    ok "dev: channel dev"
  else
    bad "dev: channel dev" "missing"
  fi
  if grep -q "$SHA_B" "$T/app/VERSION.json"; then
    ok "dev: SHA_B in VERSION.json"
  else
    bad "dev: SHA_B in VERSION.json" "missing"
  fi
  no_bad_args "dev: stub args"

  new_case dev_same
  seed_install 1.0.0-dev+aaaaaaa "$SHA_A" dev
  add_dev_release "$SHA_A"
  run_update --channel dev
  expect "dev_same: RC" "$RC" 0
  expect "dev_same: state" "$(status_get state)" current
  no_bad_args "dev_same: stub args"
}

case_dry_run() {
  new_case dry_run
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  run_update --dry-run
  expect "dry_run: RC" "$RC" 0
  expect "dry_run: state" "$(status_get state)" current
  expect "dry_run: step" "$(status_get step)" dry-run
  expect "dry_run: release_dirs" "$(release_dirs)" 0
  case "$(current_target)" in
    *releases/seed*) ok "dry_run: target is seed" ;;
    *) bad "dry_run: target is seed" "not seed" ;;
  esac
  expect "dry_run: stub_calls systemctl" "$(stub_calls systemctl)" 0
  no_bad_args "dry_run: stub args"
}

case_stop_fail() {
  new_case stop_fail
  seed_install 1.0.0
  local H
  H=$(state_hash)
  add_main_release 1.1.0 "$SHA_B"
  touch "$STATE/cp_fail"
  run_update
  expect "stop_fail: RC" "$RC" 1
  expect "stop_fail: state" "$(status_get state)" failed
  case "$(current_target)" in
    *releases/seed*) ok "stop_fail: target is seed" ;;
    *) bad "stop_fail: target is seed" "not seed" ;;
  esac
  expect "stop_fail: state_hash" "$(state_hash)" "$H"
  expect "stop_fail: stop" "$(stub_calls 'systemctl stop')" 1
  expect "stop_fail: old release restarted" "$(stub_calls 'systemctl start')" 1
  no_bad_args "stop_fail: stub args"
}

case_channel_switch() {
  local T
  new_case sw_dev_main_equal
  seed_install 0.1.0-dev+aaaaaaa "$SHA_A" dev
  add_main_release 0.1.0 "$SHA_B"
  run_update --channel main
  expect "switch dev->main equal: RC" "$RC" 0
  expect "switch dev->main equal: state" "$(status_get state)" done
  T=$(current_target)
  grep -q '"channel":"main"' "$T/app/VERSION.json" && ok "switch dev->main equal: channel" || bad "switch dev->main equal: channel" "missing"

  new_case sw_dev_main_older
  seed_install 1.0.0-dev+aaaaaaa "$SHA_A" dev
  add_main_release 0.1.0 "$SHA_B"
  run_update --channel main
  expect "switch dev->main older: RC" "$RC" 0
  expect "switch dev->main older: state" "$(status_get state)" done

  new_case sw_main_dev
  seed_install 1.0.0 "$SHA_A" main
  add_dev_release "$SHA_A"
  run_update --channel dev
  expect "switch main->dev: RC" "$RC" 0
  expect "switch main->dev: state" "$(status_get state)" done
  T=$(current_target)
  grep -q '"channel":"dev"' "$T/app/VERSION.json" && ok "switch main->dev: channel" || bad "switch main->dev: channel" "missing"
  no_bad_args "switch: stub args"
}

case_bad_conf() {
  new_case bad_conf
  seed_install 1.0.0
  printf 'bogus\n' > "$ROOT/update.conf"
  printf '{"state":"running","step":"x"}\n' > "$ROOT/update-status.json"
  run_update --from-ui
  expect "bad_conf: RC" "$RC" 1
  expect "bad_conf: state" "$(status_get state)" failed
  expect "bad_conf: step" "$(status_get step)" config
}

case_host_auto() {
  new_case host_auto
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  printf 'port=%s\nhost=auto\n' "$PORT" > "$ROOT/update.conf"
  run_update
  expect "host_auto: RC" "$RC" 0
  expect "host_auto: state" "$(status_get state)" done

  new_case host_autox
  seed_install 1.0.0
  printf 'host=autox\n' > "$ROOT/update.conf"
  printf '{"state":"running","step":"x"}\n' > "$ROOT/update-status.json"
  run_update --from-ui
  expect "host_autox: RC" "$RC" 1
  expect "host_autox: state" "$(status_get state)" failed
  expect "host_autox: step" "$(status_get step)" config
}

case_port_range() {
  local bad
  for bad in 0 00 65536 99999 -1 8o; do
    new_case "port_$bad"
    seed_install 1.0.0
    printf 'port=%s\n' "$bad" > "$ROOT/update.conf"
    printf '{"state":"running","step":"x"}\n' > "$ROOT/update-status.json"
    run_update --from-ui
    expect "port_$bad: RC" "$RC" 1
    expect "port_$bad: state" "$(status_get state)" failed
    expect "port_$bad: step" "$(status_get step)" config
  done
}

case_integrity() {
  new_case integrity_mismatch
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  printf '{"sha":"%s"}
' "$SHA_A" > "$FIX/gh/commits/v1.1.0"
  run_update
  expect "integrity_mismatch: RC" "$RC" 1
  expect "integrity_mismatch: state" "$(status_get state)" failed
  expect "integrity_mismatch: release_dirs" "$(release_dirs)" 0
  expect "integrity_mismatch: pip not run" "$(stub_calls pip)" 0
  expect "integrity_mismatch: npm not run" "$(stub_calls npm)" 0

  new_case integrity_no_commit
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  rm -f "$FIX/gh/commits/v1.1.0"
  run_update
  expect "integrity_no_commit: RC" "$RC" 1
  expect "integrity_no_commit: release_dirs" "$(release_dirs)" 0
  expect "integrity_no_commit: npm not run" "$(stub_calls npm)" 0

  new_case integrity_dev_mismatch
  seed_install 1.0.0 "$SHA_A" dev
  add_dev_release "$SHA_B"
  cp "$FIX/dl/tar.gz/$SHA_B" "$FIX/dl/tar.gz/cccccccccccccccccccccccccccccccccccccccc"
  printf '{"sha":"cccccccccccccccccccccccccccccccccccccccc"}
' > "$FIX/gh/commits/dev"
  run_update --channel dev
  expect "integrity_dev_mismatch: RC" "$RC" 1
  expect "integrity_dev_mismatch: release_dirs" "$(release_dirs)" 0

  new_case size_cap
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  PEARLIE_MAX_EXTRACTED_BYTES=10 run_update
  expect "size_cap: RC" "$RC" 1
  expect "size_cap: state" "$(status_get state)" failed
  expect "size_cap: release_dirs" "$(release_dirs)" 0
  expect "size_cap: npm not run" "$(stub_calls npm)" 0
}

case_unit_sync() {
  local heredoc
  heredoc="$(sed -n "/^cat <<'UNIT'/,/^UNIT\$/p" "$REPO/install/pearlie-install.sh" | sed '1d;$d')"
  expect "unit_sync: installer heredoc equals deploy/pearlie.service" "$heredoc" "$(cat "$REPO/deploy/pearlie.service")"
}

case_installer_defaults() {
  local rc pat
  rc=0; bash -n "$REPO/ct/pearlie.sh" || rc=$?
  expect "installer_defaults: ct/pearlie.sh syntax ok" "$rc" 0

  rc=0; bash -n "$REPO/install/pearlie-install.sh" || rc=$?
  expect "installer_defaults: install/pearlie-install.sh syntax ok" "$rc" 0

  expect "installer_defaults: no pearlie_host_setup or read -r -p in ct/pearlie.sh" "$(grep -c 'pearlie_host_setup\|read -r -p' "$REPO/ct/pearlie.sh" || true)" 0

  for pat in PEARLIE_MODE=real PEARLIE_TRUSTED_NETWORK=1 PEARLIE_STASH_TEMP_DIR=/mnt/media/stash/Temp PEARLIE_STASH_DEFAULT_DIR=/mnt/media/stash/Other PEARLIE_TRASH_DIR=/mnt/media/pearlie-trash; do
    expect "installer_defaults: $pat appears once in installer" "$(grep -c "$pat" "$REPO/install/pearlie-install.sh" || true)" 1
  done
  expect "installer_defaults: PEARLIE_HOST=auto appears once in installer" "$(grep -c 'PEARLIE_HOST=auto' "$REPO/install/pearlie-install.sh" || true)" 1
  expect "installer_defaults: host=auto appears once in installer" "$(grep -c '^host=auto' "$REPO/install/pearlie-install.sh" || true)" 1
}

case_update_integrity() {
  # moved tag
  new_case moved_tag
  seed_install 1.0.0 "$SHA_A"
  add_main_release 1.1.0 "$SHA_B"
  printf '{"sha":"%s"}\n' "$SHA_B" > "$FIX/gh/commits/v1.0.0"
  run_update --check
  expect "moved_tag: RC" "$RC" 1
  grep -q 'moved' "$ROOT/update.log" && ok "moved_tag: log says moved" || bad "moved_tag: log says moved" "$(cat "$ROOT/update.log" 2>/dev/null)"
  expect "moved_tag: release_dirs" "$(release_dirs)" 0

  new_case same_tag
  seed_install 1.0.0 "$SHA_A"
  add_main_release 1.1.0 "$SHA_B"
  printf '{"sha":"%s"}\n' "$SHA_A" > "$FIX/gh/commits/v1.0.0"
  run_update --check
  expect "same_tag: RC" "$RC" 10

  new_case tag_no_installed_commit
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  printf '{"sha":"%s"}\n' "$SHA_B" > "$FIX/gh/commits/v1.0.0"
  run_update --check
  expect "tag_no_installed_commit: RC" "$RC" 10
  grep -q 'skipped' "$ROOT/update.log" && ok "tag_no_installed_commit: skip logged" || bad "tag_no_installed_commit: skip logged" "no log"

  # corrupt gzip: stamp stays valid, the tail is cut off
  new_case corrupt_gzip
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  local tgz="$FIX/dl/tar.gz/refs/tags/v1.1.0"
  head -c -20 "$tgz" > "$tgz.cut" && cat "$tgz.cut" > "$tgz"
  run_update
  expect "corrupt_gzip: RC" "$RC" 1
  grep -q 'download corrupt' "$ROOT/update.log" && ok "corrupt_gzip: log" || bad "corrupt_gzip: log" "$(cat "$ROOT/update.log" 2>/dev/null)"
  expect "corrupt_gzip: release_dirs" "$(release_dirs)" 0

  # require_verified
  new_case verified_false
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  printf 'require_verified=on\n' >> "$ROOT/update.conf"
  printf '{"sha":"%s","commit":{"verification":{"verified":false}}}\n' "$SHA_B" > "$FIX/gh/commits/v1.1.0"
  run_update --check
  expect "verified_false: RC" "$RC" 1
  grep -q 'not signature-verified' "$ROOT/update.log" && ok "verified_false: log" || bad "verified_false: log" "no log"

  new_case verified_true
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  printf 'require_verified=on\n' >> "$ROOT/update.conf"
  printf '{"sha":"%s","commit":{"verification":{"verified":true}}}\n' "$SHA_B" > "$FIX/gh/commits/v1.1.0"
  run_update --check
  expect "verified_true: RC" "$RC" 10

  new_case verified_off
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  printf 'require_verified=off\n' >> "$ROOT/update.conf"
  printf '{"sha":"%s","commit":{"verification":{"verified":false}}}\n' "$SHA_B" > "$FIX/gh/commits/v1.1.0"
  run_update --check
  expect "verified_off: RC" "$RC" 10

  new_case verified_bad_value
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  printf 'require_verified=maybe\n' >> "$ROOT/update.conf"
  run_update --check
  expect "verified_bad_value: RC" "$RC" 1
}

# the installer functions run against the fixture server; msg_error is a stub
installer_fetch() {
  (
    msg_error() { printf 'ERR %s\n' "$*" >&2; }
    # shellcheck disable=SC1090
    source <(sed -n '/^# BEGIN fetch_update_script/,/^# END fetch_update_script/p' "$REPO/install/pearlie-install.sh")
    fetch_update_script
  ) > "$CASE/out" 2>&1
  RC=$?
}

case_installer_fetch() {
  new_case inst_ok
  add_main_release 1.1.0 "$SHA_B"
  cp "$FIX/dl/tar.gz/refs/tags/v1.1.0" "$FIX/dl/tar.gz/$SHA_B"
  installer_fetch
  expect "inst_ok: RC" "$RC" 0
  cmp -s "$REPO/deploy/pearlie-update.sh" "$CASE/nobin" && ok "inst_ok: script installed" || bad "inst_ok: script installed" "differs"

  new_case inst_wrong_stamp
  add_main_release 1.1.0 "$SHA_B"
  cp "$FIX/dl/tar.gz/refs/tags/v1.1.0" "$FIX/dl/tar.gz/$SHA_B"
  printf 'old\n' > "$CASE/nobin"
  printf '{"sha":"%s"}\n' "$SHA_A" > "$FIX/gh/commits/v1.1.0"
  cp "$FIX/dl/tar.gz/$SHA_B" "$FIX/dl/tar.gz/$SHA_A"
  installer_fetch
  expect "inst_wrong_stamp: RC" "$RC" 1
  expect "inst_wrong_stamp: old script kept" "$(cat "$CASE/nobin")" old

  new_case inst_api_down
  printf 'old\n' > "$CASE/nobin"
  installer_fetch
  expect "inst_api_down: RC" "$RC" 1
  expect "inst_api_down: old script kept" "$(cat "$CASE/nobin")" old

  new_case inst_bad_ref
  PEARLIE_REF=main installer_fetch
  expect "inst_bad_ref: RC" "$RC" 1

  # update.conf survives a re-run; a missing one is created
  local conf_block
  new_case inst_conf_keep
  conf_block="$(sed -n "/^# keep the user's settings/,/^fi\$/p" "$REPO/install/pearlie-install.sh" | sed "s#/opt/pearlie#$(mp "$ROOT")#g")"
  printf 'channel=dev\nport=9000\n' > "$ROOT/update.conf"
  bash -c "$conf_block"
  expect "inst_conf_keep: unchanged" "$(cat "$ROOT/update.conf")" "$(printf 'channel=dev\nport=9000')"
  rm -f "$ROOT/update.conf"
  bash -c "$conf_block"
  grep -q '^channel=main$' "$ROOT/update.conf" && ok "inst_conf_keep: created" || bad "inst_conf_keep: created" "missing"
}

# ---- rollback ----------------------------------------------------------------

# current = releases/newer (1.1.0), previous = releases/seed (1.0.0), backup of the old database
seed_rollback() {
  seed_install 1.0.0
  local dir="$ROOT/releases/newer/app"
  mkdir -p "$dir"
  printf '{"version":"1.1.0","channel":"main","commit":null,"built_at":"x"}\n' > "$dir/VERSION.json"
  ln -sfn "$(mp "$ROOT/releases/newer")" "$ROOT/current"
  ln -sfn "$(mp "$ROOT/releases/seed")" "$ROOT/previous"
  mkdir -p "$ROOT/backups/newer"
  printf 'db-backup\n' > "$ROOT/backups/newer/pearlie.db"
  printf 'db-live\n' > "$ROOT/data/pearlie.db"
  : > "$STUB_LOG"
}

case_previous_and_schema() {
  new_case previous_schema
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B" "file:pearlie-1.1.0/backend/app/db.py:SCHEMA_VERSION = 3"
  run_update
  expect "previous_schema: RC" "$RC" 0
  case "$(readlink "$ROOT/previous")" in
    *releases/seed*) ok "previous_schema: previous is seed" ;;
    *) bad "previous_schema: previous is seed" "got $(readlink "$ROOT/previous" || true)" ;;
  esac
  if grep -q '"schema":3' "$(current_target)/app/VERSION.json"; then
    ok "previous_schema: schema 3 in VERSION.json"
  else
    bad "previous_schema: schema 3 in VERSION.json" "$(cat "$(current_target)/app/VERSION.json")"
  fi
  new_case previous_noschema
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  run_update
  if grep -q 'schema' "$(current_target)/app/VERSION.json"; then
    bad "previous_schema: no key when unknown" "$(cat "$(current_target)/app/VERSION.json")"
  else
    ok "previous_schema: no key when unknown"
  fi
}

case_rollback_code_only() {
  new_case rollback_code
  seed_rollback
  run_update --rollback --from-ui
  expect "rollback_code: RC" "$RC" 0
  expect "rollback_code: state" "$(status_get state)" reverted
  case "$(current_target)" in
    *releases/seed*) ok "rollback_code: current is seed" ;;
    *) bad "rollback_code: current is seed" "got $(current_target)" ;;
  esac
  expect "rollback_code: db kept" "$(cat "$ROOT/data/pearlie.db")" "db-live"
  if [ -e "$ROOT/previous" ] || [ -L "$ROOT/previous" ]; then
    bad "rollback_code: previous link removed" "still there"
  else
    ok "rollback_code: previous link removed"
  fi
  if [ -e "$ROOT/backups/newer-pre-rollback" ]; then
    bad "rollback_code: no pre-rollback copy" "exists"
  else
    ok "rollback_code: no pre-rollback copy"
  fi
  no_bad_args "rollback_code: stub args"
}

case_rollback_restore() {
  new_case rollback_restore
  seed_rollback
  run_update --rollback --restore-db --from-ui
  expect "rollback_restore: RC" "$RC" 0
  expect "rollback_restore: state" "$(status_get state)" reverted
  expect "rollback_restore: db restored" "$(cat "$ROOT/data/pearlie.db")" "db-backup"
  expect "rollback_restore: live copy kept" "$(cat "$ROOT/backups/newer-pre-rollback/pearlie.db")" "db-live"
}

case_rollback_fail() {
  new_case rollback_fail
  seed_rollback
  printf '1.0.0\n' > "$STATE/bad_versions"
  run_update --rollback --restore-db --from-ui
  expect "rollback_fail: RC" "$RC" 1
  expect "rollback_fail: state" "$(status_get state)" failed
  case "$(current_target)" in
    *releases/newer*) ok "rollback_fail: current is newer again" ;;
    *) bad "rollback_fail: current is newer again" "got $(current_target)" ;;
  esac
  expect "rollback_fail: db put back" "$(cat "$ROOT/data/pearlie.db")" "db-live"
  if grep -q 'kept 1.1.0' "$ROOT/update-status.json"; then
    ok "rollback_fail: error names kept version"
  else
    bad "rollback_fail: error names kept version" "$(cat "$ROOT/update-status.json")"
  fi
}

case_rollback_none() {
  new_case rollback_none
  seed_install 1.0.0
  run_update --rollback --from-ui
  expect "rollback_none: RC" "$RC" 1
  expect "rollback_none: state" "$(status_get state)" failed
  expect "rollback_none: no systemctl stop" "$(stub_calls 'systemctl stop')" 0
  new_case rollback_nobackup
  seed_rollback
  rm -rf "$ROOT/backups/newer"
  run_update --rollback --restore-db --from-ui
  expect "rollback_nobackup: RC" "$RC" 1
  expect "rollback_nobackup: no systemctl stop" "$(stub_calls 'systemctl stop')" 0
}

case_stale_run() {
  new_case stale_run
  seed_install 1.0.0
  add_main_release 1.0.0 "$SHA_A"
  # what a killed update leaves behind
  printf '{"state":"running","step":"build","from":"1.0.0","to":"1.1.0","started_at":"x","error":null}
' > "$ROOT/update-status.json"
  : > "$ROOT/update-status.json.fXEBPI"
  mkdir -p "$ROOT/staging/junk" "$ROOT/releases/20261120125640-8167041/app"
  mkdir -p "$ROOT/releases/prevrel/app"
  ln -sfn "$(mp "$ROOT/releases/prevrel")" "$ROOT/previous"
  run_update
  expect "stale_run: RC" "$RC" 0
  expect "stale_run: state" "$(status_get state)" current
  [ ! -e "$ROOT/update-status.json.fXEBPI" ] && ok "stale_run: temp file gone" || bad "stale_run: temp file gone" "exists"
  [ ! -e "$ROOT/releases/20261120125640-8167041" ] && ok "stale_run: partial release gone" || bad "stale_run: partial release gone" "exists"
  [ -d "$ROOT/releases/prevrel" ] && ok "stale_run: previous kept" || bad "stale_run: previous kept" "removed"
  [ -d "$ROOT/releases/seed" ] && ok "stale_run: current kept" || bad "stale_run: current kept" "removed"
  [ ! -e "$ROOT/staging" ] && ok "stale_run: staging gone" || bad "stale_run: staging gone" "exists"
  no_bad_args "stale_run: stub args"
}

case_low_disk() {
  new_case low_disk
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  printf 'port=%s
min_free_mb=2048
' "$PORT" > "$ROOT/update.conf"
  printf '102400
' > "$STATE/df_avail_kb"
  run_update
  expect "low_disk: RC" "$RC" 1
  expect "low_disk: state" "$(status_get state)" failed
  expect "low_disk: step" "$(status_get step)" preflight
  expect "low_disk: error" "$(status_get error)" "not enough disk space: need 2048 MB, have 100 MB"
  expect "low_disk: release_dirs" "$(release_dirs)" 0
  expect "low_disk: stub_calls systemctl" "$(stub_calls systemctl)" 0
  expect "low_disk: nothing built" "$(stub_calls 'npm ci')" 0

  new_case enough_disk
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  printf 'port=%s
min_free_mb=2048
' "$PORT" > "$ROOT/update.conf"
  printf '4194304
' > "$STATE/df_avail_kb"
  run_update
  expect "enough_disk: RC" "$RC" 0
  expect "enough_disk: state" "$(status_get state)" done

  new_case bad_min_free
  seed_install 1.0.0
  printf 'port=%s
min_free_mb=lots
' "$PORT" > "$ROOT/update.conf"
  run_update --from-ui
  expect "bad_min_free: RC" "$RC" 1
}

case_status_no_tmp() {
  new_case status_no_tmp
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  cp "$WORK/bin/mktemp_nospace" "$WORK/bin/mktemp"
  local saved_path="$PATH"
  PATH="$(pp "$WORK/bin"):$PATH"
  run_update
  PATH="$saved_path"
  rm -f "$WORK/bin/mktemp"
  expect "status_no_tmp: RC" "$RC" 0
  expect "status_no_tmp: state" "$(status_get state)" done
  [ -z "$(ls "$ROOT"/update-status.json.* 2>/dev/null)" ] && ok "status_no_tmp: no temp files" || bad "status_no_tmp: no temp files" "left over"
}

case_download_integrity() {
  # right commit label, wrong content: tree hash from the API differs
  new_case tree_mismatch
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  printf '{"sha":"%s","commit":{"tree":{"sha":"%s"}}}
' "$SHA_B" "$(printf '0%.0s' $(seq 1 40))" > "$FIX/gh/commits/v1.1.0"
  run_update
  expect "tree_mismatch: RC" "$RC" 1
  grep -q 'does not match the commit tree' "$ROOT/update.log" && ok "tree_mismatch: log" || bad "tree_mismatch: log" "$(cat "$ROOT/update.log" 2>/dev/null)"
  expect "tree_mismatch: release_dirs" "$(release_dirs)" 0

  # API gives no tree: refuse
  new_case tree_missing
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  printf '{"sha":"%s","commit":{"tree":{}}}
' "$SHA_B" > "$FIX/gh/commits/v1.1.0"
  run_update
  expect "tree_missing: RC" "$RC" 1
  grep -q 'no tree hash' "$ROOT/update.log" && ok "tree_missing: log" || bad "tree_missing: log" "$(cat "$ROOT/update.log" 2>/dev/null)"

  # a download base outside GitHub and loopback is refused before any request
  new_case foreign_source
  seed_install 1.0.0
  add_main_release 1.1.0 "$SHA_B"
  PEARLIE_UPDATE_DOWNLOAD_BASE="https://example.com/x" run_update
  expect "foreign_source: RC" "$RC" 1
  grep -q 'refusing PEARLIE_UPDATE_DOWNLOAD_BASE' "$CASE/out" && ok "foreign_source: message" || bad "foreign_source: message" "$(cat "$CASE/out")"
}

CASES=(case_nothing_newer case_check case_release_pick case_success case_build_fail case_bad_health case_lock case_malicious case_integrity case_aborted case_dev case_dry_run case_stop_fail case_channel_switch case_bad_conf case_host_auto case_port_range case_unit_sync case_installer_defaults case_previous_and_schema case_rollback_code_only case_rollback_restore case_rollback_fail case_rollback_none case_update_integrity case_installer_fetch case_stale_run case_low_disk case_status_no_tmp case_download_integrity)

for c in "${CASES[@]}"; do
  "$c"
done

if symlinks_work; then
  echo "== real ln/mv/readlink run =="
  MODE_REAL=1
  export MODE_REAL
  case_success
  case_bad_health
else
  echo "SKIP real-ln run: symlinks unavailable here (stubs only)"
fi
finish
