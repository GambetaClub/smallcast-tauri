#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

npm ci --silent
node original.mjs
cargo build --quiet --release --locked --manifest-path recommend/Cargo.toml
(cd .. && blood build rank.cli.main -o parity/out/rank)
node compare.mjs out/rank recommend/target/release/recommend-reference
