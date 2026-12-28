#!/bin/sh
set -eu
cd "$(dirname "$0")"
: "${BLOOD:=blood}"
mkdir -p .build
(cd .. && "$BLOOD" build store.parity.main -o parity/.build/store)
cargo build --quiet --release --locked --manifest-path rust/Cargo.toml
exec python3 parity.py .build/store rust/target/release/parity "$@"
