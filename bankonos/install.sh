#!/bin/sh
# bankonOS installer — the sovereign Bitcoin workstation, provisioned cleanly.
# Rewrite of the 2024 ad-hoc scripts: POSIX sh (ash/OpenBSD-sh/bash), MULTI-OS (favours Alpine and
# OpenBSD, with Debian/Ubuntu compatibility), modular, idempotent, verified — no GUI editors, no
# hardcoded single-version downloads, no `curl|bash`, no secrets.
#
#   sh install.sh                       # detect OS, choose components interactively
#   sh install.sh --only base,bitcoin,bankon --yes
#   sh install.sh --os alpine --dry-run
#   COMPONENTS="base dev bitcoin bankon harden" sh install.sh --yes
#
# Components:  base · dev · bitcoin · bankon · ai · harden        (see component_* functions)
set -eu

# 3-level logging (shared lib if reachable; inline fallback keeps the script standalone)
_ld="$(cd "$(dirname "$0")" 2>/dev/null && pwd || echo .)"
for _p in "$_ld/lib/log.sh" "$_ld/../lib/log.sh" "$_ld/../../lib/log.sh"; do [ -r "$_p" ] && { . "$_p"; break; }; done
if ! command -v log_info >/dev/null 2>&1; then
  : "${BANKON_LOG:=1}"
  log_info(){ [ "${BANKON_LOG:-1}" -ge 1 ] && printf "\033[38;5;208m▸ %s\033[0m\n" "$*"; return 0; }
  log_warn(){ printf "WARN: %s\n" "$*" >&2; }
  die(){ printf "ERROR: %s\n" "$*" >&2; exit 1; }
  log_debug(){ [ "${BANKON_LOG:-1}" -ge 2 ] && printf "  · %s\n" "$*" >&2; return 0; }
  log_run(){ [ "${DRY:-0}" = 1 ] && { printf "   [dry-run] %s\n" "$*"; return 0; }; eval "$@"; }
fi
say(){ log_info "$@"; }; warn(){ log_warn "$@"; }; run(){ log_run "$@"; }
VERSION="2.0.0"
DRY=0; YES=0; ONLY=""; OS_FORCE=""
BANKON_DIR="${BANKON_DIR:-$HOME/bankon-tools}"

# ── tiny UI ──────────────────────────────────────────────────────────────────
have() { command -v "$1" >/dev/null 2>&1; }

# ── args ─────────────────────────────────────────────────────────────────────
while [ $# -gt 0 ]; do
  case "$1" in
    --only) ONLY="$2"; shift 2 ;;
    --only=*) ONLY="${1#*=}"; shift ;;
    --os) OS_FORCE="$2"; shift 2 ;;
    --os=*) OS_FORCE="${1#*=}"; shift ;;
    --dry-run) DRY=1; shift ;;
    --yes|-y) YES=1; shift ;;
    --quiet|-q) BANKON_LOG=0; shift ;;
    --verbose|-v|--debug) BANKON_LOG=2; shift ;;
    --log) log_setfile "$2" || true; shift 2 ;;
    --log=*) log_setfile "${1#*=}" || true; shift ;;
    --version) echo "bankonOS installer $VERSION"; exit 0 ;;
    -h|--help) sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) die "unknown arg: $1 (try --help)" ;;
  esac
done

# ── OS + package-manager abstraction (Alpine/OpenBSD favoured, Debian-compatible) ──
detect_os() {
  [ -n "$OS_FORCE" ] && { echo "$OS_FORCE"; return; }
  if [ -f /etc/alpine-release ]; then echo alpine
  elif [ "$(uname -s)" = OpenBSD ]; then echo openbsd
  elif [ -f /etc/debian_version ]; then echo debian
  elif have apk; then echo alpine
  elif have pkg_add; then echo openbsd
  elif have apt-get; then echo debian
  else echo unknown; fi
}
OS="$(detect_os)"

SUDO=""
[ "$(id -u)" != 0 ] && have sudo && SUDO="sudo"
[ "$(id -u)" != 0 ] && [ -z "$SUDO" ] && [ "$OS" = openbsd ] && have doas && SUDO="doas"

pkg_update() {
  case "$OS" in
    alpine)  run "$SUDO apk update" ;;
    openbsd) : ;;                                   # pkg_add resolves from PKG_PATH; no explicit update
    debian)  run "$SUDO apt-get update -y" ;;
  esac
}
pkg_install() {   # pkg_install pkg1 pkg2 …  (names are already OS-appropriate via pkgname())
  [ -z "$*" ] && return 0
  case "$OS" in
    alpine)  run "$SUDO apk add --no-cache $*" ;;
    openbsd) run "$SUDO pkg_add -I $*" ;;
    debian)  run "$SUDO DEBIAN_FRONTEND=noninteractive apt-get install -y $*" ;;
    *) die "unsupported OS '$OS' — install these manually: $*" ;;
  esac
}
# map a generic tool → the package name on this OS (only where they differ)
pkgname() {
  case "$1:$OS" in
    python:alpine) echo "python3 py3-pip" ;;
    python:openbsd) echo "python3" ;;
    python:debian) echo "python3 python3-pip python3-venv" ;;
    build:alpine) echo "build-base" ;;
    build:openbsd) echo "gmake" ;;
    build:debian) echo "build-essential" ;;
    node:alpine) echo "nodejs npm" ;;
    node:*) echo "nodejs npm" ;;
    go:openbsd) echo "go" ;;
    go:*) echo "go golang" ;;
    rust:*) echo "rust cargo" ;;
    *) echo "$1" ;;   # same name everywhere (git, curl, tmux, gnupg, ...)
  esac
}

confirm() {
  [ "$YES" = 1 ] && return 0
  printf '   proceed with [%s]? [y/N] ' "$1"; read -r a; [ "$a" = y ] || [ "$a" = Y ]
}

# ── components (each idempotent; skips what's already present) ─────────────────
component_base() {
  say "base — core utilities (git, curl, gnupg, tmux, jq)"
  pkg_update
  # shellcheck disable=SC2046
  pkg_install $(pkgname git) $(pkgname curl) $(pkgname gnupg) tmux jq ca-certificates
  pkg_install $(pkgname python)
}

component_dev() {
  say "dev — Go, Node, Rust, build toolchain (the sovereign dev workstation)"
  # shellcheck disable=SC2046
  pkg_install $(pkgname build)
  have go   || pkg_install $(pkgname go)
  have node || pkg_install $(pkgname node)
  have cargo|| pkg_install $(pkgname rust)
}

component_bitcoin() {
  say "bitcoin — Bitcoin Core (via BANKON's verified installer if present, else package)"
  if [ -x "$BANKON_DIR/bankon" ]; then
    run "\"$BANKON_DIR/bankon\" install-core"       # SHA256SUMS-verified official tarball
  elif [ "$OS" = openbsd ]; then
    pkg_install bitcoin
  elif [ "$OS" = alpine ]; then
    pkg_install bitcoin || warn "bitcoin not in apk main — use BANKON's install-core or build from source"
  else
    warn "clone github.com/cypherpunk2048/bankon-tools and run: ./bankon install-core"
  fi
}

component_vault() {
  # bankon-vault on ANY OS with correct vault handling. `cryptography` ships a compiled backend, so
  # on Alpine (musl) and OpenBSD we install the SYSTEM package (a bare pip build needs a toolchain);
  # `embit` is pure-Python. We also ensure the vault's key-hygiene tools exist per OS.
  say "vault — bankon-vault (encrypted keys · signature gating · frozen storage)"
  # 1) crypto deps — system package where a pip build would otherwise be needed
  case "$OS" in
    alpine)  pkg_install py3-cryptography py3-pip python3 ;;
    openbsd) pkg_install py3-cryptography py3-pip ;;
    debian)  pkg_install python3-cryptography python3-pip python3-venv ;;
  esac
  # embit (pure Python) via pip; --break-system-packages where the distro externally-manages pip
  if [ "$DRY" = 1 ]; then say "   [dry-run] pip install --user embit"; else
    python3 -m pip install --user --quiet embit 2>/dev/null \
      || python3 -m pip install --user --quiet --break-system-packages embit 2>/dev/null || true
  fi
  # 2) key-hygiene tools the vault uses (all OPTIONAL — the vault degrades honestly without them):
  #    shred (traceless erase), tomb (LUKS frozen backend, Linux-only), swap tooling.
  case "$OS" in
    alpine)  pkg_install coreutils || true; have cryptsetup || pkg_install cryptsetup || true ;;   # busybox shred lacks -n
    debian)  pkg_install coreutils || true; have tomb || pkg_install tomb || warn "tomb optional (LUKS frozen storage)" ;;
    openbsd) say "   OpenBSD: shred≈none (use 'rm -P'); Tomb/LUKS is Linux-only — use the RAM-vault + softraid(4)CRYPTO" ;;
  esac
  # 3) run the vault's own OS-aware installer if the source is here; else pip-install path only
  if [ -f "$BANKON_DIR/bankon-vault/install.sh" ]; then
    run "sh \"$BANKON_DIR/bankon-vault/install.sh\""
  fi
  # 4) correct vault handling — the RAM/tmpfs vault path differs per OS
  case "$OS" in
    alpine|debian) say "   RAM-vault: export BANKON_VAULT_PATH=/dev/shm/vault  (amnesic, disk-free)" ;;
    openbsd)       say "   RAM-vault: mount an mfs/tmpfs and set BANKON_VAULT_PATH there (no /dev/shm on OpenBSD)" ;;
  esac
  say "   create keys AIR-GAPPED (ICE AIRGAP) + 'swapoff'/encrypted-swap — see bankon-vault SECURITY.md"
}

component_bankon() {
  say "bankon — the sovereign stack (bankon-tools + bankon-vault + ICE)"
  if [ ! -d "$BANKON_DIR" ]; then
    have git || pkg_install $(pkgname git)
    run "git clone https://github.com/cypherpunk2048/bankon-tools \"$BANKON_DIR\""
  else
    say "  bankon-tools present at $BANKON_DIR"
  fi
  component_vault
  say "  ICE (thermal/airgap/firewall + BANKON_VAULT frozen storage): $BANKON_DIR/../ICE or ~/ICE"
}

component_ai() {
  say "ai — local LLM inference (ollama)"
  if have ollama; then say "  ollama present"; return; fi
  if [ "$OS" = openbsd ]; then warn "ollama has no OpenBSD build — skip (use a Linux box for inference)"; return; fi
  run "curl -fsSL https://ollama.com/install.sh -o /tmp/ollama.install"
  say "  fetched official ollama installer to /tmp/ollama.install — review, then: sh /tmp/ollama.install"
}

component_reach() {
  say "reach — inbound without router admin: tor (onion service) + i2pd (I2P SAM) — docs/tor.md · docs/I2P.md"
  case "$OS" in
    alpine)  pkg_install tor i2pd || warn "i2pd is in apk community — enable the community repo" ;;
    openbsd) pkg_install tor i2pd || true ;;
    debian)
      pkg_install tor || true
      # Ubuntu/Mint's packaged i2pd 2.39.0 segfaults at start (SIGSEGV, 2026-10-28); the project's PPA carries the current release.
      if have add-apt-repository || pkg_install software-properties-common; then
        run "$SUDO add-apt-repository -y ppa:purplei2p/i2pd" || warn "could not add ppa:purplei2p/i2pd — Debian proper: use repo.i2pd.xyz (see docs/I2P.md §6)"
        pkg_update || warn "apt-get update reported errors (usually unrelated stale repos) — continuing with the lists it did fetch"
      fi
      pkg_install i2pd || warn "i2pd not installed — see docs/I2P.md §6"
      ;;
  esac
  run "$SUDO systemctl enable --now tor" 2>/dev/null || true
  run "$SUDO systemctl enable --now i2pd" 2>/dev/null || true
  say "  then in BANKON Qt: ICE → 🔌 Connections → Reachability → enable Tor onion / enable I2P (writes bitcoin.conf, restarts Core)"
}

component_harden() {
  say "harden — sovereign posture (firewall + no swap-to-disk for key ops)"
  case "$OS" in
    alpine)  pkg_install iptables awall || true ;;
    openbsd) say "  OpenBSD pf is built-in — enable /etc/pf.conf rules manually" ;;
    debian)  pkg_install ufw || true; run "$SUDO ufw --force enable" || true ;;
  esac
  say "  for key generation/signing: run air-gapped (ICE AIRGAP) and 'swapoff -a' — see bankon-vault SECURITY.md"
}

# ── run selected components ────────────────────────────────────────────────────
ALL="base dev bitcoin bankon vault ai reach harden"
SEL="${ONLY:-${COMPONENTS:-}}"
if [ -z "$SEL" ]; then
  if [ "$YES" = 1 ]; then SEL="base bitcoin bankon harden"       # sane default set
  else
    say "components: $ALL"
    printf '   which to install? [base bitcoin bankon harden] : '; read -r SEL
    [ -z "$SEL" ] && SEL="base bitcoin bankon harden"
  fi
fi
SEL="$(echo "$SEL" | tr ',' ' ')"

say "bankonOS $VERSION · OS=$OS · pkgmgr=$( [ "$OS" = alpine ] && echo apk || { [ "$OS" = openbsd ] && echo pkg_add || echo apt; } ) · components: $SEL"
[ "$OS" = unknown ] && die "unsupported OS — bankonOS favours Alpine/OpenBSD, works on Debian/Ubuntu"
confirm "$SEL" || die "aborted"

for c in $SEL; do
  case " $ALL " in *" $c "*) "component_$c" ;; *) warn "unknown component '$c' — skipped" ;; esac
done

say "✓ bankonOS provisioning complete ($SEL). Sovereign, verifiable, yours."
[ "$DRY" = 1 ] && say "(dry-run — nothing was changed)"
