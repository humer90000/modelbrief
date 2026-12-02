#!/bin/sh
# Builds the desk on this machine and publishes it only on 127.0.0.1.
set -eu
cd "$(dirname "$0")"

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker is required. Install Docker, then run this again."
  exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
  echo "Docker Compose is required. It comes with Docker Desktop and with the compose plugin."
  exit 1
fi

port_busy() {
  if command -v ss >/dev/null 2>&1; then
    ss -ltn | grep -q ":$1 "
    return
  fi
  if command -v netstat >/dev/null 2>&1; then
    netstat -ltn | grep -q ":$1 "
    return
  fi
  return 1
}

pick_port() {
  p=18480
  while [ "$p" -lt 19000 ]; do
    if ! port_busy "$p"; then
      echo "$p"
      return
    fi
    p=$((p + 1))
  done
  echo 18480
}

if [ -f .env ]; then
  echo "Using the port and secret already in .env"
else
  port=$(pick_port)
  secret=$(od -An -N 24 -tx1 /dev/urandom | tr -d ' \n')
  if [ -z "$secret" ]; then
    echo "Could not read /dev/urandom."
    exit 1
  fi
  printf 'PORT=%s\nAPP_SECRET=%s\n' "$port" "$secret" > .env
  echo "Picked port $port. The signing secret is in .env. Leave that file on this machine."

  name=""
  if [ -t 0 ]; then
    printf 'Teach only on this machine, or also from a name like train.shop.com?\n'
    printf 'Press Enter for this machine only, or type the name: '
    read name || name=""
  fi
  case "$name" in
    "" ) ;;
    *[!A-Za-z0-9.-]* )
      echo "That name was not used. The desk stays on this machine."
      name=""
      ;;
    *.* ) ;;
    * )
      echo "That name was not used. The desk stays on this machine."
      name=""
      ;;
  esac

  if [ -n "$name" ]; then
    if command -v caddy >/dev/null 2>&1; then
      cat > desk.proxy.conf <<EOF
$name {
  reverse_proxy 127.0.0.1:$port
}
EOF
      echo "Caddy is on this machine. desk.proxy.conf is a snippet. It was not installed."
      echo "Add it to the Caddy file you already use, then reload Caddy yourself."
    elif command -v nginx >/dev/null 2>&1; then
      cat > desk.proxy.conf <<EOF
# Put this location inside the server block you already have for $name.
# Leave listen 443 and the certificate lines where they are.
location / {
  proxy_pass http://127.0.0.1:$port;
  proxy_set_header Host \$host;
  proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
  proxy_set_header X-Forwarded-Proto \$scheme;
}
EOF
      echo "nginx is on this machine. desk.proxy.conf is a snippet. It was not installed."
      echo "Paste it into the site file for $name, then reload nginx yourself."
    else
      echo "The desk is on this machine at http://127.0.0.1:$port"
      echo "To open it as $name, point that name at http://127.0.0.1:$port from the web server that already owns ports 80 and 443."
    fi
  fi
fi

docker compose up -d --build
port=$(grep '^PORT=' .env | head -n 1 | cut -d= -f2-)
echo "Open http://127.0.0.1:${port:-18480} on this machine. The first page asks for a password."
echo "This script did not set that password, the model key, or the program that already talks to customers."
