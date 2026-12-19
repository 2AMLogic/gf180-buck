#!/usr/bin/env bash
# sim/setup-pdk.sh -- install the simulation PDK pinned in sim/pdk.json into
# a directory of your choice, verify it, and print the GF180_PDK_PATH to
# export. It is how a machine whose fleet PDK is another revision (decision
# record 0012) gets the pinned one without touching a host-managed path.
#
#   sim/setup-pdk.sh [--dest DIR]   # install if absent, verify, print the variant dir
#   sim/setup-pdk.sh --check [...]  # verify the install that is there; never download
#
# <dest> is --dest, else $GF180_PDK_DEST, else
# ${XDG_CACHE_HOME:-$HOME/.cache}/gf180-buck/pdk -- a user-writable cache
# path, never ~/.ciel, ~/.volare or ~/.local. The install lands at
# <dest>/versions/<revision>/<variant>, the layout sim/lib/pdk_env.sh reads
# the revision from. For xschem and the simulation decks, the resolved path
# must contain no colon, whitespace, single or double quote, semicolon,
# ampersand, vertical bar or backslash.
#
# On success stdout carries exactly one line, the variant directory, so
#   GF180_PDK_PATH="$(sim/setup-pdk.sh)" && export GF180_PDK_PATH
# is the whole invocation. Everything else goes to stderr. Exit 0 only when
# the tree at that path passes sim/env.sh (pinned revision and both model
# file sha256 values) and has the PDK symbols required for netlisting.
#
# The bytes are the official volare release (efabless/volare, tag
# gf180mcu-<revision>). They are downloaded and extracted into a staging
# directory next to the destination, gated there, and published by a single
# rename, so a partial or corrupt tree is never visible at the final path.
# Rerunning on a verified install downloads nothing; an install that is there
# and does not verify is reported and left alone.
#
# Test hook: PDK_PIN_FILE=<path> reads a different pdk.json (as in env.sh).

set -euo pipefail

release_repo=efabless/volare

usage() {
  cat >&2 <<'EOF'
usage: sim/setup-pdk.sh [--dest DIR] [--check]
  --dest DIR   install root; default $GF180_PDK_DEST, else
               ${XDG_CACHE_HOME:-$HOME/.cache}/gf180-buck/pdk
               resolved path must contain no colon, whitespace, single or double
               quote, semicolon, ampersand, vertical bar or backslash
  --check      verify the install at <dest>/versions/<revision>/<variant>
               (model pin and required PDK symbols) and print its path; never download
stdout is the variant directory to export as GF180_PDK_PATH.
EOF
}

fail() { echo "setup-pdk.sh: $1: $2" >&2; exit "${3:-1}"; }
note() { echo "setup-pdk.sh: $*" >&2; }
usage_error() { usage; echo "setup-pdk.sh: USAGE: $1" >&2; exit 2; }

dest="${GF180_PDK_DEST:-}"
check_only=false
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dest)   [[ -n "${2:-}" ]] || usage_error "--dest needs a directory"; dest="$2"; shift 2 ;;
    --check)  check_only=true; shift ;;
    -h|--help) usage; exit 0 ;;
    *) usage_error "unknown argument '$1'" ;;
  esac
done

for tool in jq sha256sum dirname realpath; do
  command -v "$tool" >/dev/null 2>&1 || fail MISSING_TOOL "$tool not found on PATH"
done
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
pin="${PDK_PIN_FILE:-$here/pdk.json}"
[[ -f "$pin" ]] || fail NO_PIN_FILE "$pin not found"
variant="$(jq -r .variant "$pin")"
revision="$(jq -r .revision "$pin")"

if [[ -z "$dest" ]]; then
  cache="${XDG_CACHE_HOME:-}"
  [[ "$cache" == /* ]] || cache="$HOME/.cache"
  dest="$cache/gf180-buck/pdk"
fi
[[ "$dest" == /* ]] || dest="$PWD/$dest"

# Protect both the managed directory names and their physical locations.
managed_dirs=("$HOME/.ciel" "$HOME/.volare" "$HOME/.local")
for managed in "${managed_dirs[@]}"; do
  resolved="$(realpath -m -- "$managed")" || fail BAD_DEST "cannot resolve $managed"
  managed_dirs+=("$resolved")
done

# check_dest: refuse an install root this script must not write.
check_dest() {
  local managed
  for managed in "${managed_dirs[@]}"; do
    [[ "$1" != "$managed" && "$1" != "$managed"/* ]] \
      || fail BAD_DEST "$1 is inside $managed, which is not this script's to write (the fleet's or volare's own tree); choose another --dest"
  done
  case "$1" in
    */versions|*/versions/*)
      fail BAD_DEST "$1 contains a '/versions' path element; sim/env.sh reads the revision from the first '/versions/<revision>/' segment of the resolved path" ;;
  esac
  [[ ! -e "$1" || -d "$1" ]] || fail BAD_DEST "$1 exists and is not a directory"
}
check_dest "$dest"

# Resolve even nonexistent destinations before mkdir can follow a symlink
# or create an intermediate directory. Read the NUL-delimited result so that
# even trailing whitespace is preserved for validation.
IFS= read -r -d '' dest < <(realpath -mz -- "$dest") || fail BAD_DEST "cannot resolve destination"
check_dest "$dest"
# xschem splits its library path on colons. The smoke deck substitutes model
# paths with sed and passes them to ngspice in unquoted .include and .lib lines.
case "$dest" in
  *:*)
    fail BAD_DEST "xschem splits its library path at the colon in '$dest'. Please choose another --dest." ;;
  *"'"*|*'"'*|*';'*)
    fail BAD_DEST "ngspice cannot read '$dest' as an unquoted model path containing a quote or semicolon. Please choose another --dest." ;;
  *[[:space:]]*|*'&'*|*'|'*|*\\*)
    fail BAD_DEST "resolved destination '$dest' contains whitespace or sed replacement metacharacters (&, |, backslash); choose another --dest for the simulation decks" ;;
esac
final="$dest/versions/$revision/$variant"

# Require a physical versions/revision/variant hierarchy under dest. In
# particular, an existing versions symlink could redirect publication.
check_install_location() {
  local path resolved
  for path in "$dest/versions" "$dest/versions/$revision" "$final"; do
    resolved="$(realpath -m -- "$path")" || fail BAD_DEST "cannot resolve $path"
    [[ "$resolved" == "$path" && ! -L "$path" ]] \
      || fail BAD_DEST "$path resolves to $resolved; expected a directory under $dest"
  done
}
check_install_location

# gate DIR: run sim/env.sh, the repository's PDK gate, against DIR in a
# subshell, then check the six PDK symbols used by design/schematics/*.sch.
# The other symbols come from xschem's device library or that source directory
# (see design/schematics/xschemrc and the symbol coverage test).
gate() {
  (
    unset PDK PDK_ROOT
    # shellcheck source=env.sh
    GF180_PDK_PATH="$1" PDK_PIN_FILE="$pin" source "$here/env.sh" >/dev/null || exit 1
    for symbol in cap_mim_2f0fF.sym nfet_03v3.sym nfet_06v0.sym \
                  pfet_03v3.sym pfet_06v0.sym ppolyf_u.sym; do
      path="$1/libs.tech/xschem/symbols/$symbol"
      [[ -f "$path" && -r "$path" && -s "$path" ]] \
        || fail PDK_MISMATCH "required xschem symbol missing, empty or unreadable: $path"
    done
  )
}

if [[ -e "$final" ]]; then
  if gate "$final"; then
    note "verified $final"
    echo "$final"
    exit 0
  fi
  fail PDK_MISMATCH "$final exists but does not pass verification (message above); it was not changed. Remove it to re-install"
fi

if $check_only; then
  found=""
  shopt -s nullglob
  for entry in "$dest"/versions/*; do found+="$(basename "$entry") "; done
  shopt -u nullglob
  if [[ -n "$found" ]]; then
    fail PDK_MISMATCH "$variant at the pinned revision $revision is not installed under $dest/versions (found: ${found% }). Run sim/setup-pdk.sh without --check to install it"
  fi
  fail PDK_NOT_FOUND "$final is not installed ($dest/versions holds nothing). Run sim/setup-pdk.sh without --check to install it"
fi

for tool in gh tar zstd python3; do
  command -v "$tool" >/dev/null 2>&1 || fail MISSING_TOOL "$tool not found on PATH"
done

mkdir -p "$dest"
stage="$(mktemp -d "$dest/.stage.XXXXXXXX")"
trap 'rm -rf -- "$stage"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
# Staged one /versions/<revision>/ level down, so sim/env.sh reads the same
# revision from the staged path it will read from the published one.
staged="$stage/versions/$revision/$variant"
mkdir -p "$stage/assets" "$staged"

tag="gf180mcu-$revision"
note "downloading release $tag from $release_repo"
gh release download "$tag" --repo "$release_repo" --dir "$stage/assets" \
  || fail DOWNLOAD_FAILED "gh release download $tag --repo $release_repo exited $?"

shopt -s nullglob
assets=("$stage"/assets/*.tar.zst)
shopt -u nullglob
[[ ${#assets[@]} -gt 0 ]] || fail DOWNLOAD_FAILED "$tag has no .tar.zst assets under $stage/assets"

note "extracting $variant from ${#assets[@]} assets"
for asset in "${assets[@]}"; do
  tar -I zstd -xf "$asset" -C "$staged" --strip-components=1 "$variant" \
    || fail INSTALL_FAILED "extracting $(basename "$asset") exited $?"
done

if ! gate "$staged"; then
  fail PDK_MISMATCH "the downloaded release $tag does not pass verification (message above); nothing was installed"
fi

# Reuse the revision parent even when it already holds other variants. Publish
# only the verified variant by rename(2), which keeps the final slot atomic.
check_install_location
mkdir -p "$dest/versions/$revision" \
  || fail INSTALL_FAILED "could not create the revision directory $dest/versions/$revision"
check_install_location
# An already-present slot, even an empty one, needs verification. Concurrent
# installers publish nonempty trees, so rename cannot overwrite their result.
if [[ -e "$final" ]] || ! python3 -c 'import os, sys; os.rename(sys.argv[1], sys.argv[2])' \
     "$staged" "$final" 2>/dev/null; then
  # Another run published while this one was staging. Its tree stands only if
  # it verifies; this run's staged copy is discarded with the staging dir.
  check_install_location
  [[ -d "$final" ]] \
    || fail INSTALL_FAILED "could not publish the staged variant to $final"
  gate "$final" \
    || fail PDK_MISMATCH "$final was published by another run and does not pass verification (message above); this run's verified copy was discarded with its staging directory"
  note "another run installed $final first; verified it"
  echo "$final"
  exit 0
fi

note "installed and verified $final"
echo "$final"
