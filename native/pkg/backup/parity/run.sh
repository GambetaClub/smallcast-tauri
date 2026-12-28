#!/bin/sh
set -eu
cd "$(dirname "$0")"
: "${BLOOD:=blood}"
: "${PYTHON:=python3}"
# Packages only see each other inside one workspace, and the store's `lock` is not public: both are arranged in a copy.
copy=.build/packages
for package in live store backup; do
  mkdir -p "$copy/$package/parity"
  rm -f "${copy:?}/${package:?}"/*.blood "${copy:?}/${package:?}"/parity/*.blood
  cp "../../$package"/*.blood "$copy/$package/"
  cp "../../$package"/parity/*.blood "$copy/$package/parity/"
done
sed 's/^priv fn lock(/pub fn lock(/' ../../store/file.blood > "$copy/store/file.blood"
echo 'Workspace { members: ["live", "store", "backup"] }' > "$copy/workspace.blood"
(cd "$copy/backup" && "$BLOOD" build backup.parity.main -o ../../backup)
cargo build --quiet --release --locked --manifest-path rust/Cargo.toml
exec "$PYTHON" parity.py .build/backup rust/target/release/parity "$@"
