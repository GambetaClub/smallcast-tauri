use std::{env, fs, path::Path};

fn main() {
    let source = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../../../desktop/src-tauri/src");
    println!("cargo:rerun-if-changed={}", source.display());
    let out = env::var("OUT_DIR").unwrap();

    // commands.rs and actions.rs need all of Tauri, so the functions under test are cut out of them unchanged.
    let commands = [cut(&source, "commands.rs", "pub async fn search_screenshots("), cut(&source, "commands.rs", "pub async fn execute_app(")];
    fs::write(Path::new(&out).join("commands.rs"), commands.join("\n")).unwrap();

    // Except that the branch for macOS runs on every system.
    let open_url = cut(&source, "actions.rs", "fn open_url(");
    let mac = "#[cfg(target_os = \"macos\")]";
    let other = "#[cfg(not(target_os = \"macos\"))]";
    assert_eq!((open_url.matches(mac).count(), open_url.matches(other).count()), (1, 1), "actions.rs no longer has one branch for macOS");
    let open_url = open_url.replace(mac, "#[cfg(all())]").replace(other, "#[cfg(any())]");
    let actions = [cut(&source, "actions.rs", "fn substitute_placeholders("), open_url];
    fs::write(Path::new(&out).join("actions.rs"), actions.join("\n")).unwrap();

    // Here the harness decides whether iTerm2 is installed.
    let docker = fs::read_to_string(source.join("docker_ps.rs")).unwrap();
    let parts: Vec<&str> = docker.split("\"/Applications/iTerm.app\"").collect();
    assert_eq!(parts.len(), 2, "docker_ps.rs no longer checks for iTerm2 once");
    fs::write(Path::new(&out).join("docker_ps.rs"), parts.join("&crate::iterm_path()")).unwrap();
}

fn cut(source: &Path, file: &str, start: &str) -> String {
    let text = fs::read_to_string(source.join(file)).unwrap();
    let lines: Vec<&str> = text.lines().collect();
    let at = lines.iter().position(|l| l.starts_with(start)).unwrap_or_else(|| panic!("no `{start}` in {file}"));
    let end = at + lines[at..].iter().position(|l| *l == "}").unwrap();
    lines[at..=end].join("\n")
}
