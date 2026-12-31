#!/bin/bash
# Deploy one verified origin/main revision, and restore the old one on failure.
# first_time_setup.sh installs this as /usr/local/sbin/goobydesk-mcp-deploy.
set -eEuo pipefail

PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH
umask 022

APP_DIR=/var/www/GoobyDesk-MCP
ENV_FILE=/etc/goobydesk-mcp.env
SERVICE_NAME=goobydesk-mcp.service
LOCK_DIR=/run/goobydesk-mcp-deploy
DEFAULT_PORT=5201
HEALTH_ATTEMPTS=15

run_git() {
    /usr/bin/env -i PATH="$PATH" HOME=/root GIT_CONFIG_GLOBAL=/dev/null \
        GIT_CONFIG_NOSYSTEM=1 GIT_TERMINAL_PROMPT=0 \
        git -c core.hooksPath=/dev/null -C "$APP_DIR" "$@"
}

install_dependencies() {
    /usr/bin/env -i PATH="$PATH" HOME=/root \
        "$APP_DIR/venv/bin/python" -I -m pip install --no-input \
        -r "$APP_DIR/requirements.txt"
}

read_setting() {
    # Print the last value of a setting in the service's environment file.
    sed -n "s/^$1=//p" "$ENV_FILE" | tail -n 1 | tr -d "\"' \r"
}

is_healthy() {
    # A request without an API key gets 401 when the server is working.
    local host port status_code
    host=$(read_setting GOOBYDESK_MCP_HOST)
    port=$(read_setting GOOBYDESK_MCP_PORT)
    case "$host" in ""|0.0.0.0) host=127.0.0.1 ;; esac

    for ((attempt = 1; attempt <= HEALTH_ATTEMPTS; attempt++)); do
        sleep 1
        status_code=$(curl --noproxy '*' --silent --output /dev/null --max-time 3 \
            --write-out '%{http_code}' "http://$host:${port:-$DEFAULT_PORT}/mcp") || true
        if [ "$status_code" = 401 ] \
            && systemctl is-active --quiet "$SERVICE_NAME"; then
            return 0
        fi
    done
    echo "ERROR: $SERVICE_NAME did not answer correctly" >&2
    return 1
}

activate() {
    # Callers test the result, which turns off "set -e", so chain every step.
    install_dependencies && systemctl restart "$SERVICE_NAME" && is_healthy
}

check_revision() {
    local tracked_changes
    if [ "$(run_git symbolic-ref --quiet --short HEAD)" != main ]; then
        echo "ERROR: Deployment checkout must be on main" >&2
        return 1
    fi
    tracked_changes=$(run_git status --porcelain --untracked-files=no)
    if [ -n "$tracked_changes" ]; then
        echo "ERROR: Deployment checkout has tracked local changes" >&2
        return 1
    fi
    run_git fetch --no-tags --prune origin main
    if ! run_git merge-base --is-ancestor HEAD "$EXPECTED_SHA" \
        || ! run_git merge-base --is-ancestor "$EXPECTED_SHA" FETCH_HEAD; then
        echo "ERROR: Requested revision is not a fast-forward on origin/main" >&2
        return 1
    fi
}

deploy() {
    local previous_sha
    check_revision
    previous_sha=$(run_git rev-parse HEAD)

    run_git merge --ff-only "$EXPECTED_SHA"
    if activate; then
        echo "Deployed revision: $EXPECTED_SHA"
        return 0
    fi

    echo "ERROR: Deployment failed; restoring $previous_sha" >&2
    if run_git reset --hard "$previous_sha" && activate; then
        echo "Restored the previous revision." >&2
    else
        echo "ERROR: Restore failed. Run: journalctl -u $SERVICE_NAME" >&2
    fi
    return 1
}

is_full_sha() {
    # SHA-1 repositories use 40 characters. SHA-256 ones, like this one, use 64.
    [[ "$1" =~ ^([0-9a-f]{40}|[0-9a-f]{64})$ ]]
}

main() {
    if [ "$EUID" -ne 0 ] || [ "$#" -ne 1 ] \
        || ! is_full_sha "${1:-}"; then
        echo "ERROR: Run as root with exactly one full lowercase commit SHA" >&2
        return 1
    fi
    EXPECTED_SHA=$1
    install -d -o root -g root -m 0700 "$LOCK_DIR"
    exec 9>"$LOCK_DIR/lock"
    if ! flock -n 9; then
        echo "ERROR: Another deployment is already running" >&2
        return 1
    fi
    deploy
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    main "$@"
fi
