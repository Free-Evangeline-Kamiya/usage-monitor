#!/usr/bin/env bash
set -euo pipefail

[[ $# == 0 || ( $# == 1 && $1 == --dry-run ) ]] || exit 2
df -h
incus storage list
incus network list
incus profile show default

name=usage-monitor
create=(incus launch images:ubuntu/24.04 "$name" -c security.privileged=false
    -c limits.cpu=1 -c limits.memory=1GiB -d root,size=10GiB -c boot.autostart=true)
printf '%s ' "${create[@]}"
echo
if [[ ${1:-} == --dry-run ]]; then exit 0; fi
read -rp '空き容量・プール・ネットワークを確認して作成しますか？ [y/N] ' answer
[[ $answer == y ]] || exit 1

"${create[@]}"
if ! incus exec "$name" -- test -c /dev/net/tun; then
    incus config device add "$name" tun unix-char path=/dev/net/tun
fi
incus exec "$name" -- bash -se <<'SETUP'
id -u usage-monitor >/dev/null 2>&1 || useradd --system --user-group --home-dir /var/lib/usage-monitor --shell /usr/sbin/nologin usage-monitor
install -d -m 755 /opt/usage-monitor
install -d -m 750 -g usage-monitor /etc/usage-monitor/secrets
if [[ ! -e /etc/usage-monitor/providers.json ]]; then
    echo '[]' | install -m 0640 -o root -g usage-monitor /dev/stdin /etc/usage-monitor/providers.json
fi
install -d -m 700 -o usage-monitor -g usage-monitor /var/lib/usage-monitor{,/backups}
SETUP
