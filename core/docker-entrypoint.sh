#!/bin/sh
# Docker creates a missing bind-mounted folder as root, which the app user cannot write to.
# Take ownership of the data folder, then continue as that unprivileged user.
set -e
if [ "$(id -u)" = "0" ]; then
  mkdir -p /app/data
  chown -R helix:helix /app/data
  export HOME=/home/helix
  exec setpriv --reuid=helix --regid=helix --init-groups "$@"
fi
exec "$@"
