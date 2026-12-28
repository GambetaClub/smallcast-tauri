#!/bin/sh
# Programs that only write down how they were called, and give made-up answers.
set -eu
bin=$1
mkdir -p "$bin"

stand_in() {
  { printf '#!/bin/sh\nPATH=/usr/bin:/bin\necho "%s $*" >> "$HOME/ran.log"\n' "$(basename "$1")"; cat; } > "$1"
  chmod +x "$1"
}
for name in open osascript pmset; do stand_in "$bin/$name" < /dev/null; done
echo 'exit 1' | stand_in "$bin/defaults"
echo 'echo "# branch.head main"' | stand_in "$bin/git"
stand_in "$bin/docker" <<'EOF'
if [ -e "$HOME/hang" ]; then echo $$ >> "$HOME/hung"; exec sleep 30; fi
echo '{"ID":"c0ffee","Names":"blue-db","Image":"postgres","Status":"Up 2 hours","Ports":"5432"}'
EOF
stand_in "$bin/gh" <<'EOF'
row='"title":"TITLE","author":{"login":"sam"},"url":"https://example.com/URL","createdAt":"2026-01-02T03:04:05Z","labels":[],"assignees":[],"isDraft":false'
say() { echo "[{\"number\":7,$row,\"repository\":{\"nameWithOwner\":\"acme/blue\"}}]" | sed "s/TITLE/$1/;s/URL/$2/"; }
case "$*" in
--version) echo gh ;;
"pr list"*) say "Paint it blue" pull ;;
"search issues"*) say "Assigned leak" assigned ;;
*--search*) say "Found leak" found ;;
*) say "Open leak" issue ;;
esac
EOF
stand_in "$bin/ps" <<'EOF'
case "$*" in
*ppid=*) echo "4242 1 05:00 ttys009 claude claude --resume" ;;
*) echo "4343 05:00 node node /x/node_modules/vite/bin/vite.js" ;;
esac
EOF
stand_in "$bin/lsof" <<'EOF'
case "$*" in
*cwd*) printf "p1\nn$HOME/project\n" ;;
*) printf 'p4343\nn*:5173\n' ;;
esac
EOF
stand_in "$bin/fsearch" <<'EOF'
kind=f root= term=
for word in $1; do
  case $word in
  kind:dir) kind=d ;;
  in:*) root=$(echo "$word" | cut -d'"' -f2) ;;
  *:*) ;;
  *) term=$word ;;
  esac
done
find "$root" -path '*/Library' -prune -o -name '.*' -prune -o -type $kind -iname "*$term*" -print | {
  printf '{"hits":['
  comma=
  while read -r path; do
    printf '%s{"path":"%s","score":1.0,"mtime":%s}' "$comma" "$path" "$(stat -f %m "$path")"
    comma=,
  done
  printf ']}'
}
EOF

# macOS inspects a new program the first time it runs, which can take seconds on a busy Mac.
HOME=$(mktemp -d)
export HOME
mkdir "$HOME/project"
for name in open osascript pmset git docker gh ps lsof; do "$bin/$name" > /dev/null & done
"$bin/fsearch" "in:\"$HOME\"" > /dev/null
wait
rm -r "$HOME"
