#!/usr/bin/env python3
"""
Auto-Skill-Builder SessionEnd Hook.
Fires on ALL session terminations (including hard exits like Ctrl+C).
Cannot block - logs detected patterns for pickup at next session start.
"""

import json
import os
import sys
import subprocess
from datetime import datetime, timezone

PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.expanduser("~/.claude/auto-skill-builder.json")
PENDING_PATH = os.path.expanduser("~/.claude/auto-skill-builder-pending.json")
SCRIPTS_DIR = os.path.join(PLUGIN_ROOT, "scripts")


def load_config():
    try:
        with open(CONFIG_PATH, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"enabled": False}


def load_state(cwd):
    state_path = os.path.join(cwd, ".claude", "auto-skill-builder-state.local.json")
    try:
        with open(state_path, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_pending(patterns, session_id, cwd):
    """Save patterns to the pending file for next session pickup."""
    pending = {
        "session_id": session_id,
        "cwd": cwd,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "patterns": patterns,
    }
    try:
        with open(PENDING_PATH, 'w') as f:
            json.dump(pending, f, indent=2)
    except OSError:
        pass


def main():
    try:
        hook_input = json.loads(sys.stdin.read())
    except json.JSONDecodeError:
        sys.exit(0)

    session_id = hook_input.get("session_id", "")
    transcript_path = hook_input.get("transcript_path", "")
    cwd = hook_input.get("cwd", os.getcwd())

    # Check if enabled
    config = load_config()
    if not config.get("enabled", False):
        sys.exit(0)

    # Check if Stop hook already handled this session
    state = load_state(cwd)
    if state.get("stop_hook_handled"):
        sys.exit(0)

    # Check transcript exists
    if not transcript_path or not os.path.exists(transcript_path):
        sys.exit(0)

    # Run transcript analysis
    try:
        analyze_script = os.path.join(SCRIPTS_DIR, "analyze_transcript.py")
        result = subprocess.run(
            [sys.executable, analyze_script, transcript_path, CONFIG_PATH],
            capture_output=True, text=True, timeout=12
        )
        if result.returncode != 0:
            sys.exit(0)
        analysis = json.loads(result.stdout)
    except (subprocess.TimeoutExpired, json.JSONDecodeError, FileNotFoundError):
        sys.exit(0)

    patterns = analysis.get("patterns_found", [])
    if not patterns:
        sys.exit(0)

    # Run existing skill check
    try:
        check_script = os.path.join(SCRIPTS_DIR, "check_existing_skills.py")
        result = subprocess.run(
            [sys.executable, check_script],
            input=json.dumps(patterns),
            capture_output=True, text=True, timeout=8
        )
        if result.returncode == 0:
            check_result = json.loads(result.stdout)
            novel_patterns = check_result.get("novel_patterns", patterns)
        else:
            novel_patterns = patterns
    except (subprocess.TimeoutExpired, json.JSONDecodeError, FileNotFoundError):
        novel_patterns = patterns

    if not novel_patterns:
        sys.exit(0)

    # Save to pending file for next session
    save_pending(novel_patterns, session_id, cwd)
    sys.exit(0)


if __name__ == "__main__":
    main()
