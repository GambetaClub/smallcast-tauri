import { lists, rows } from "./rows.mjs";

const [program, reference] = process.argv.slice(2);
const seeds = (n) => Array.from({ length: n }, (_, i) => i);

const assembled = await lists(program, reference, seeds(300));
console.log(`list assembly: ${assembled.commands.length} commands and settings panes, ${assembled.count} lists against the Rust functions; mismatches: ${assembled.failures.length}`);
const drawn = await rows(program, seeds(400));
console.log(`row text: ${drawn.count} rows against the original component; mismatches: ${drawn.failures.length}`);
const failures = [...assembled.failures, ...drawn.failures];
for (const f of failures.slice(0, 10)) console.log(f);
process.exit(failures.length ? 1 : 0);
