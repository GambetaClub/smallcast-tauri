#!/bin/sh
set -eu
cd "$(dirname "$0")"
: "${BLOOD:=blood}"
: "${PYTHON:=python3}"
# The shared package.lock is not this package's to change, so the two packages are built in a copy with a lock of its own.
copy=.build/packages
for package in store migrate; do
  mkdir -p "$copy/$package/parity"
  rm -f "${copy:?}/${package:?}"/*.blood "${copy:?}/${package:?}"/parity/*.blood
  cp "../../$package"/*.blood "$copy/$package/"
  cp "../../$package"/parity/*.blood "$copy/$package/parity/"
done
echo 'Workspace { members: ["store", "migrate"] }' > "$copy/workspace.blood"
(cd "$copy" && "$BLOOD" pkg lock && "$BLOOD" build migrate.parity.main -o ../migrate && "$BLOOD" build store.parity.main -o ../store)
cargo build --quiet --release --locked --manifest-path ../../store/parity/rust/Cargo.toml --target-dir .build/rust
exec "$PYTHON" parity.py .build/migrate .build/store .build/rust/release/parity "$@"
