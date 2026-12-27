#!/usr/bin/env bash
# Provision rootless Docker on a GitHub-hosted ubuntu-24.04 runner by Docker's rootless guide
# (https://docs.docker.com/engine/security/rootless/) and select its `rootless` context, the way an
# operator does before qualifying (doc/hosts.md: discovery scrubs DOCKER_HOST, so the context selects
# the daemon). Runner provisioning only: it changes the runner, never Empirica or its qualification.
#
#   $1 = systemd  keep the cgroup v2 controllers user@.service delegates by default
#   $1 = all      add the guide's drop-in, Delegate=cpu cpuset io memory pids
#
# Without delegated cpu, memory and pids controllers the rootless daemon cannot enforce the limits the
# qualification requires, and the qualification refuses (resource-limits-unavailable): that is the
# expected evidence for the first variant on a runner whose systemd does not delegate them.
set -euo pipefail
delegation=${1:?usage: setup-rootless-docker.sh systemd|all}
case "$delegation" in systemd|all) ;; *) echo "unknown delegation: $delegation" >&2; exit 2 ;; esac
uid=$(id -u)
user=$(id -un)

echo "::group::rootless extras matching the installed engine"
sudo apt-get update -q
if ! apt-cache policy docker-ce-rootless-extras | grep -q 'Candidate: [0-9]'; then
  # The runner's engine did not come from Docker's apt repository: add it, as Docker's install guide does.
  sudo install -m 0755 -d /etc/apt/keyrings
  sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  codename=$(. /etc/os-release && echo "$VERSION_CODENAME")
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $codename stable" \
    | sudo tee /etc/apt/sources.list.d/docker-rootless.list >/dev/null
  sudo apt-get update -q
fi
version=$(dpkg-query -W -f '${Version}' docker-ce 2>/dev/null || true)
package=docker-ce-rootless-extras
if [ -n "$version" ] && apt-cache madison docker-ce-rootless-extras | grep -qF "| $version |"; then
  package="docker-ce-rootless-extras=$version"
else
  echo "::warning::no docker-ce-rootless-extras for the installed docker-ce '${version:-none}'; installing the newest"
fi
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q uidmap dbus-user-session "$package"
echo "::endgroup::"

echo "::group::stop the rootful daemon"
sudo systemctl disable --now docker.service docker.socket
sudo rm -f /var/run/docker.sock
echo "::endgroup::"

echo "::group::AppArmor and unprivileged user namespaces"
if [ "$(sysctl -n kernel.apparmor_restrict_unprivileged_userns 2>/dev/null || echo 0)" = 1 ] \
    && ! grep -rqs 'rootlesskit' /etc/apparmor.d/; then
  # Ubuntu 24.04 restricts unprivileged user namespaces; the guide's profile lets rootlesskit create one.
  sudo tee /etc/apparmor.d/usr.bin.rootlesskit >/dev/null <<'PROFILE'
abi <abi/4.0>,
include <tunables/global>

/usr/bin/rootlesskit flags=(unconfined) {
  userns,

  include if exists <local/usr.bin.rootlesskit>
}
PROFILE
  sudo apparmor_parser -r /etc/apparmor.d/usr.bin.rootlesskit
fi
echo "::endgroup::"

echo "::group::cgroup v2 delegation: $delegation"
if [ "$delegation" = all ]; then
  sudo mkdir -p /etc/systemd/system/user@.service.d
  printf '[Service]\nDelegate=cpu cpuset io memory pids\n' | sudo tee /etc/systemd/system/user@.service.d/delegate.conf
  sudo systemctl daemon-reload
  if systemctl is-active -q "user@$uid.service"; then sudo systemctl restart "user@$uid.service"; fi
fi
sudo loginctl enable-linger "$user"
export XDG_RUNTIME_DIR="/run/user/$uid"
export DBUS_SESSION_BUS_ADDRESS="unix:path=$XDG_RUNTIME_DIR/bus"
for _ in $(seq 60); do [ -S "$XDG_RUNTIME_DIR/bus" ] && break; sleep 0.5; done
[ -S "$XDG_RUNTIME_DIR/bus" ] || { echo "the systemd user manager for $user did not start" >&2; exit 1; }
cat "/sys/fs/cgroup/user.slice/user-$uid.slice/user@$uid.service/cgroup.controllers"
echo "::endgroup::"

echo "::group::dockerd-rootless-setuptool.sh install"
dockerd-rootless-setuptool.sh install
for _ in $(seq 60); do docker --context rootless info >/dev/null 2>&1 && break; sleep 1; done
docker context use rootless
docker info
echo "::endgroup::"
