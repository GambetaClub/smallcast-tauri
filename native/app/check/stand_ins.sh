#!/bin/sh
# Programs that only write down how they were called, and give made-up answers.
set -eu
bin=$1
mkdir -p "$bin"

stand_in() {
  { printf '#!/bin/sh\nPATH=/usr/bin:/bin\necho "%s $*" >> "$HOME/ran.log"\n' "$(basename "$1")"; cat; } > "$1"
  chmod +x "$1"
}
for name in open osascript; do stand_in "$bin/$name" < /dev/null; done
echo 'exit 1' | stand_in "$bin/defaults"
# The backup talks to a remote in the same home folder, so it gets the real git.
stand_in "$bin/git" <<'EOF'
case "$*" in
*user.name=smallcast*)
  case "$*" in *" fetch "*) if [ -e "$HOME/hang" ]; then echo $$ >> "$HOME/hung"; exec sleep 30; fi ;; esac
  case "$*" in *" add "*) if [ -e "$HOME/hang-add" ]; then echo $$ >> "$HOME/hung"; exec sleep 30; fi ;; esac
  exec git "$@" ;;
esac
echo "# branch.head main"
EOF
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
stand_in "$bin/pmset" <<'EOF'
case "$*" in *batt) printf ' -InternalBattery-0 (id=0)\t87%%; discharging; 4:23 remaining present: true\n' ;; esac
EOF
stand_in "$bin/sysctl" <<'EOF'
case "$2" in
hw.memsize) echo 17179869184 ;;
hw.ncpu) echo 10 ;;
hw.model) echo Mac99,1 ;;
machdep.cpu.brand_string) echo "Apple M9" ;;
vm.loadavg) echo "{ 7.20 2.12 1.98 }" ;;
kern.memorystatus_level) echo 85 ;;
kern.boottime) echo "{ sec = 1767323045, usec = 1 } Fri Jan 2" ;;
esac
EOF
stand_in "$bin/vm_stat" <<'EOF'
if [ -e "$HOME/hang" ]; then echo $$ >> "$HOME/hung"; exec sleep 30; fi
echo "Mach Virtual Memory Statistics: (page size of 16384 bytes)"
echo "Pages active: 300000."
echo "Pages wired down: 200000."
echo "Pages occupied by compressor: 100000."
EOF
stand_in "$bin/df" <<'EOF'
echo "Filesystem 1024-blocks Used Available Capacity iused ifree %iused Mounted on"
echo "/dev/disk1 900000000 1 300000000 1% 1 1 0% /"
EOF
echo 'echo blue-mac' | stand_in "$bin/hostname"
echo 'case $1 in *Name) echo macOS ;; *) echo 26.0 ;; esac' | stand_in "$bin/sw_vers"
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
for name in open osascript pmset git docker gh ps lsof sysctl vm_stat df hostname sw_vers; do "$bin/$name" > /dev/null & done
"$bin/fsearch" "in:\"$HOME\"" > /dev/null
wait
rm -r "$HOME"
