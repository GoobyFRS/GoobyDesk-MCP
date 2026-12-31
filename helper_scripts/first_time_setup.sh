#!/bin/bash
# Install GoobyDesk-MCP as a systemd service. Safe to run again.
#
#   sudo git clone https://github.com/GoobyFRS/GoobyDesk-MCP.git /var/www/GoobyDesk-MCP
#   sudo bash /var/www/GoobyDesk-MCP/helper_scripts/first_time_setup.sh [runner-user]
#
# runner-user is the account of the GitHub Actions runner. When given, it may
# run the deploy command, and nothing else, as root.
set -euo pipefail

PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH
umask 022

APP_DIR=/var/www/GoobyDesk-MCP
ENV_FILE=/etc/goobydesk-mcp.env
DEPLOY_COMMAND=/usr/local/sbin/goobydesk-mcp-deploy
SUDOERS_FILE=/etc/sudoers.d/goobydesk-mcp-deploy
SERVICE_NAME=goobydesk-mcp.service
SERVICE_USER=goobydesk-mcp
RUNNER_USER=${1:-}

fail() {
    echo "ERROR: $1" >&2
    exit 1
}

[ "$EUID" -eq 0 ] || fail "Run this script as root"
for required_command in git python3 curl flock systemctl useradd visudo; do
    command -v "$required_command" >/dev/null || fail "$required_command is not installed"
done
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' \
    || fail "Python 3.10 or newer is required"
[ -d "$APP_DIR/.git" ] && [ ! -L "$APP_DIR" ] || fail "Clone GoobyDesk-MCP to $APP_DIR first"
if [ -n "$RUNNER_USER" ]; then
    [[ "$RUNNER_USER" =~ ^[a-z_][a-z0-9_-]*$ ]] || fail "Invalid runner user name"
    id "$RUNNER_USER" >/dev/null 2>&1 || fail "User $RUNNER_USER does not exist"
fi

id "$SERVICE_USER" >/dev/null 2>&1 \
    || useradd --system --user-group --home-dir /nonexistent --no-create-home \
        --shell /usr/sbin/nologin "$SERVICE_USER"

# Root owns the code, so the service cannot change it.
chown -hR root:root "$APP_DIR"
chmod -R u+rwX,go+rX,go-w "$APP_DIR"
python3 -m venv "$APP_DIR/venv"
"$APP_DIR/venv/bin/python" -I -m pip install --no-input -r "$APP_DIR/requirements.txt"

if [ ! -e "$ENV_FILE" ]; then
    cat > "$ENV_FILE" <<'SETTINGS'
# GoobyDesk installations made before v1.1.50 may use port 8000.
GOOBYDESK_API_BASE_URL=http://127.0.0.1:5200
GOOBYDESK_MCP_HOST=127.0.0.1
GOOBYDESK_MCP_PORT=5201
# Host names clients use, such as the reverse proxy's name, separated by commas.
GOOBYDESK_MCP_ALLOWED_HOSTS=
SETTINGS
fi

install -o root -g root -m 0755 "$APP_DIR/helper_scripts/deploy_production.sh" \
    "$DEPLOY_COMMAND"

if [ -n "$RUNNER_USER" ]; then
    temporary_sudoers=$(mktemp)
    trap 'rm -f "$temporary_sudoers"' EXIT
    echo "$RUNNER_USER ALL=(root) NOPASSWD: $DEPLOY_COMMAND" > "$temporary_sudoers"
    visudo -cqf "$temporary_sudoers" || fail "The sudo rule is not valid"
    install -o root -g root -m 0440 "$temporary_sudoers" "$SUDOERS_FILE"
fi

cat > "/etc/systemd/system/$SERVICE_NAME" <<UNIT
[Unit]
Description=GoobyDesk MCP server
Wants=network-online.target
After=network-online.target goobydesk.service

[Service]
User=$SERVICE_USER
Group=$SERVICE_USER
WorkingDirectory=$APP_DIR
EnvironmentFile=$ENV_FILE
Environment=PYTHONDONTWRITEBYTECODE=1
ExecStart=$APP_DIR/venv/bin/python -m goobydesk_mcp.server
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectHome=true
ProtectSystem=strict
UMask=0077

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable "$SERVICE_NAME"
systemctl restart "$SERVICE_NAME"

echo "GoobyDesk-MCP is installed. Settings: $ENV_FILE"
echo "Check it with: systemctl status $SERVICE_NAME"
