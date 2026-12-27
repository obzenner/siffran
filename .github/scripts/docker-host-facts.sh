#!/usr/bin/env bash
# Write what the runner's Docker host is to $1, for the qualification artifact: the kernel, the cgroup
# hierarchy and the controllers delegated to this user, the selected context, and `docker version` and
# `docker info`. Read-only; a fact that cannot be read is written as such, never fatal.
set -uo pipefail
out=${1:?usage: docker-host-facts.sh <file>}
uid=$(id -u)
{
  echo "== uname";            uname -a
  echo "== os-release";       cat /etc/os-release
  echo "== id";               id
  echo "== cgroup fs";        stat -fc %T /sys/fs/cgroup
  echo "== root controllers"; cat /sys/fs/cgroup/cgroup.controllers
  echo "== user@$uid controllers"
  cat "/sys/fs/cgroup/user.slice/user-$uid.slice/user@$uid.service/cgroup.controllers" 2>&1
  echo "== user@ Delegate";   systemctl show "user@$uid.service" -p Delegate -p DelegateControllers 2>&1
  echo "== userns sysctl";    sysctl kernel.apparmor_restrict_unprivileged_userns 2>&1
  echo "== docker CLI";       command -v docker; readlink -f "$(command -v docker)"
  echo "== docker context";   docker context ls 2>&1
  echo "== docker version";   docker version 2>&1
  echo "== docker info";      docker info 2>&1
} > "$out" 2>&1
cat "$out"
exit 0
