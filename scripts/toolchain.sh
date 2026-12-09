#!/usr/bin/env bash
# Idempotent EDA toolchain for Engram in a fresh Ubuntu 24.04 cloud container (docs/PLAN.md sec. 9).
# Installs into $HOME/eda and $HOME/pdk. Re-running skips what is already present.
# Verify: engram env   (every line must say a path / ok)
set -euo pipefail
EDA=${EDA:-$HOME/eda}; PDK_ROOT=${PDK_ROOT:-$HOME/pdk}; JOBS=${JOBS:-$(nproc)}
MAGIC_REV=0a0690f68ace63ed2fd715bf5a72bf49824862f9      # Magic 8.3.711
NETGEN_REV=6135d490f385c41e82aa72f9828e94cc0147141f     # netgen 1.5.336
PDK_HASH=0fe599b2afb6708d281543108caf8310912f54af       # open_pdks build used by Fulcrum OTA
OPENRAM_TAG=v1.2.50
FAKERAM_REV=a2c856eacdeda5a97e23891378ba34792a3acd3c
mkdir -p "$EDA/src" "$PDK_ROOT"
log() { printf '\n== %s\n' "$*"; }

log "apt packages"
if ! command -v ngspice >/dev/null || ! command -v klayout >/dev/null; then
  sudo_cmd=""; [ "$(id -u)" = 0 ] || sudo_cmd=sudo
  $sudo_cmd apt-get update -qq
  $sudo_cmd apt-get install -y -qq build-essential git tcl-dev tk-dev libcairo2-dev m4 csh \
    libx11-dev libglu1-mesa-dev zstd ngspice klayout python3-pip >/dev/null
fi

build_tcl_tool() {  # name repo rev
  local name=$1 repo=$2 rev=$3
  if [ -x "$EDA/bin/$name" ]; then echo "$name present"; return; fi
  rm -rf "$EDA/src/$name"; git clone -q "$repo" "$EDA/src/$name"
  git -C "$EDA/src/$name" checkout -q "$rev"
  (cd "$EDA/src/$name" && ./configure --prefix="$EDA" >/dev/null && make -j"$JOBS" >/dev/null && make install >/dev/null)
}
log "Magic"; build_tcl_tool magic https://github.com/RTimothyEdwards/magic.git "$MAGIC_REV"
log "netgen"; build_tcl_tool netgen https://github.com/RTimothyEdwards/netgen.git "$NETGEN_REV"

log "SKY130A PDK ($PDK_HASH)"
# The volare CLI needs the GitHub API, which the container proxy refuses; release assets work.
if [ ! -f "$PDK_ROOT/sky130A/libs.tech/magic/sky130A.magicrc" ] || [ ! -d "$PDK_ROOT/sky130A/libs.ref/sky130_fd_pr" ]; then
  tmp=$(mktemp -d)
  for a in common sky130_fd_sc_hd sky130_fd_pr; do
    curl -sSfL -o "$tmp/$a.tar.zst" \
      "https://github.com/efabless/volare/releases/download/sky130-$PDK_HASH/$a.tar.zst"
    tar --zstd -xf "$tmp/$a.tar.zst" -C "$PDK_ROOT"
  done
  rm -rf "$tmp"
fi
# The PDK's magicrc hard-codes the volare build path.
mkdir -p "$HOME/.volare/volare/sky130/build"
ln -sfn "$PDK_ROOT" "$HOME/.volare/volare/sky130/build/$PDK_HASH"

log "OpenRAM $OPENRAM_TAG + SKY130 SRAM cell library"
if [ ! -d "$EDA/openram" ]; then
  git clone -q --depth 1 --branch "$OPENRAM_TAG" https://github.com/VLSIDA/OpenRAM.git "$EDA/openram"
fi
if [ ! -d "$EDA/openram/technology/sky130/maglef_lib" ]; then
  # OpenRAM's install also copies one std cell from the skywater-pdk source tree; shim it
  # from open_pdks instead of cloning the multi-GB skywater-pdk repo.
  D="$PDK_ROOT/skywater-pdk/libraries/sky130_fd_sc_hd/latest/cells/dlxtn"; mkdir -p "$D"
  (cd "$D" && "$EDA/bin/magic" -dnull -noconsole -rcfile "$PDK_ROOT/sky130A/libs.tech/magic/sky130A.magicrc" >/dev/null 2>&1 <<TCL
gds read $PDK_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/gds/sky130_fd_sc_hd.gds
load sky130_fd_sc_hd__dlxtn_1
gds write sky130_fd_sc_hd__dlxtn_1.gds
quit -noprompt
TCL
  )
  python3 - "$PDK_ROOT" <<'PY'
import re, sys
root = sys.argv[1]
src = open(f"{root}/sky130A/libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice").read()
m = re.search(r"\.subckt sky130_fd_sc_hd__dlxtn_1 .*?\.ends", src, re.S | re.I)
open(f"{root}/skywater-pdk/libraries/sky130_fd_sc_hd/latest/cells/dlxtn/sky130_fd_sc_hd__dlxtn_1.spice", "w").write(m.group(0) + "\n")
PY
  (cd "$EDA/openram" && PDK_ROOT="$PDK_ROOT" make sky130-install >/dev/null)
fi

log "bsg_fakeram + CACTI"
if [ ! -x "$EDA/bsg_fakeram/tools/cacti/cacti" ]; then
  rm -rf "$EDA/bsg_fakeram"; git clone -q https://github.com/bespoke-silicon-group/bsg_fakeram.git "$EDA/bsg_fakeram"
  git -C "$EDA/bsg_fakeram" checkout -q "$FAKERAM_REV"
  (cd "$EDA/bsg_fakeram" && make tools >/dev/null)
fi

log "done"; echo "export PDK_ROOT=$PDK_ROOT PATH=$EDA/bin:\$PATH"
