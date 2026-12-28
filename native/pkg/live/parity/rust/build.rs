use std::{env, fs, path::Path};

fn main() {
    let source = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../../../desktop/src-tauri/src");
    println!("cargo:rerun-if-changed={}", source.display());
    let out = env::var("OUT_DIR").unwrap();

    // commands.rs needs all of Tauri, so the one function that merges the screenshot folders is cut out of it unchanged.
    let commands = fs::read_to_string(source.join("commands.rs")).unwrap();
    let lines: Vec<&str> = commands.lines().collect();
    let at = lines.iter().position(|l| l.starts_with("pub async fn search_screenshots(")).unwrap();
    let end = at + lines[at..].iter().position(|l| *l == "}").unwrap();
    fs::write(Path::new(&out).join("commands.rs"), lines[at..=end].join("\n")).unwrap();

    // The only change to an original module: the harness decides whether iTerm2 is installed.
    let docker = fs::read_to_string(source.join("docker_ps.rs")).unwrap();
    let parts: Vec<&str> = docker.split("\"/Applications/iTerm.app\"").collect();
    assert_eq!(parts.len(), 2, "docker_ps.rs no longer checks for iTerm2 once");
    fs::write(Path::new(&out).join("docker_ps.rs"), parts.join("&crate::iterm_path()")).unwrap();
}
