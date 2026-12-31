"""Tests for the deployment script, with privileged commands replaced."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

DEPLOY_SCRIPT = (
    Path(__file__).resolve().parent.parent / "helper_scripts" / "deploy_production.sh"
)
BASH = shutil.which("bash")
NEW_SHA = "a" * 64
OLD_SHA = "b" * 64

COMMAND_STUBS = r"""
source ./deploy.sh
ENV_FILE="$PWD/service.env"
EVENTS="$PWD/events"
HEALTH_ATTEMPTS=2
printf 'GOOBYDESK_MCP_HOST=0.0.0.0\nGOOBYDESK_MCP_PORT=5999\n' > "$ENV_FILE"
echo "$OLD_SHA" > revision
run_git() {
    echo "git $*" >> "$EVENTS"
    case "$1" in
        symbolic-ref) if [ "$SCENARIO" = branch ]; then echo other; else echo main; fi ;;
        status) if [ "$SCENARIO" = dirty ]; then echo ' M README.md'; fi ;;
        merge-base)
            if [ "$SCENARIO" = older ] && [ "$3" = HEAD ]; then return 1; fi
            if [ "$SCENARIO" = unmerged ] && [ "$3" = "$NEW_SHA" ]; then return 1; fi ;;
        rev-parse) cat revision ;;
        merge|reset) echo "$3" > revision ;;
    esac
}
install_dependencies() {
    echo dependencies >> "$EVENTS"
    if [ "$SCENARIO" = dependencies ] && [ "$(cat revision)" = "$NEW_SHA" ]; then
        return 1
    fi
}
systemctl() { echo "systemctl $*" >> "$EVENTS"; }
curl() {
    echo "curl ${*: -1}" >> "$EVENTS"
    if [ "$SCENARIO" = unhealthy ] && [ "$(cat revision)" = "$NEW_SHA" ]; then
        printf 000
        return 7
    fi
    printf 401
}
sleep() { :; }
EXPECTED_SHA=$NEW_SHA
deploy
"""


def bash_works() -> bool:
    if BASH is None:
        return False
    return subprocess.run([BASH, "-c", "exit 0"], capture_output=True).returncode == 0


pytestmark = pytest.mark.skipif(not bash_works(), reason="Bash is required")


def run_deployment(directory, scenario):
    """Run the real deploy function and return its result, events, and revision."""
    shutil.copy(DEPLOY_SCRIPT, directory / "deploy.sh")
    result = subprocess.run(
        [BASH, "-c", COMMAND_STUBS],
        cwd=directory,
        env=os.environ
        | {"SCENARIO": scenario, "NEW_SHA": NEW_SHA, "OLD_SHA": OLD_SHA},
        capture_output=True,
        text=True,
        check=False,
    )
    events = (directory / "events").read_text(encoding="utf-8").splitlines()
    revision = (directory / "revision").read_text(encoding="utf-8").strip()
    return result, events, revision


@pytest.mark.parametrize(
    ("revision", "accepted"),
    [
        ("a" * 40, True),
        ("a" * 64, True),
        ("", False),
        ("main", False),
        ("a" * 39, False),
        ("a" * 50, False),
        ("a" * 65, False),
        ("A" * 64, False),
        ("a" * 64 + "\n", False),
    ],
)
def test_accepts_only_full_commit_ids(revision, accepted):
    result = subprocess.run(
        [BASH, "-c", 'source "$1"; is_full_sha "$2"', "bash", DEPLOY_SCRIPT, revision],
        capture_output=True,
        check=False,
    )

    assert (result.returncode == 0) is accepted


def test_deploys_and_checks_the_configured_port(tmp_path):
    result, events, revision = run_deployment(tmp_path, "success")

    assert result.returncode == 0, result.stderr
    assert revision == NEW_SHA
    steps = [
        f"git merge --ff-only {NEW_SHA}",
        "dependencies",
        "systemctl restart goobydesk-mcp.service",
        "curl http://127.0.0.1:5999/mcp",
    ]
    assert [event for event in events if event in steps] == steps


@pytest.mark.parametrize("scenario", ["branch", "dirty", "older", "unmerged"])
def test_refused_revision_changes_nothing(tmp_path, scenario):
    result, events, revision = run_deployment(tmp_path, scenario)

    assert result.returncode != 0
    assert revision == OLD_SHA
    assert not any(event.startswith(("systemctl", "dependencies")) for event in events)


@pytest.mark.parametrize("scenario", ["dependencies", "unhealthy"])
def test_failed_deployment_restores_the_old_revision(tmp_path, scenario):
    result, events, revision = run_deployment(tmp_path, scenario)

    assert result.returncode != 0
    assert revision == OLD_SHA
    assert "Restored the previous revision." in result.stderr
    assert events[-1] == "systemctl is-active --quiet goobydesk-mcp.service"
