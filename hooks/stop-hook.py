#!/usr/bin/env python3
"""
Auto-Skill-Builder Stop Hook.
Fires on graceful session exits. Analyzes the transcript for repeated
workflow patterns and blocks the stop to propose building skills.
"""

import json
import os
import sys
import subprocess

PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.expanduser("~/.claude/auto-skill-builder.json")
SCRIPTS_DIR = os.path.join(PLUGIN_ROOT, "scripts")


def load_config():
    """Load the auto-skill-builder config."""
    try:
        with open(CONFIG_PATH, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"enabled": False}


def get_state_path(cwd, session_id):
    """Get the session state file path."""
    state_dir = os.path.join(cwd, ".claude")
    os.makedirs(state_dir, exist_ok=True)
    return os.path.join(state_dir, "auto-skill-builder-state.local.json")


def load_state(state_path):
    """Load the session state."""
    try:
        with open(state_path, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_state(state_path, state):
    """Save the session state."""
    try:
        with open(state_path, 'w') as f:
            json.dump(state, f, indent=2)
    except OSError:
        pass


def ralph_loop_active(cwd):
    """Check if ralph-loop is currently active."""
    ralph_state = os.path.join(cwd, ".claude", "ralph-loop.local.md")
    return os.path.exists(ralph_state)


def build_skill_instructions(patterns):
    """Build the reason/instructions payload for Claude."""
    pattern_descriptions = []
    for i, pattern in enumerate(patterns, 1):
        desc = pattern.get("description", "Unknown pattern")
        occurrences = pattern.get("occurrences_total", pattern.get("occurrences", 0))
        cross = " (across multiple sessions)" if pattern.get("cross_session") else ""
        examples = pattern.get("examples", [])

        section = f"### Pattern {i}: {desc}\n"
        section += f"- **Occurrences**: {occurrences}{cross}\n"

        if pattern.get("action_sequence"):
            steps = " -> ".join(pattern["action_sequence"])
            section += f"- **Workflow steps**: {steps}\n"

        if examples:
            section += "- **Examples**:\n"
            for ex in examples[:2]:
                if isinstance(ex, list):
                    section += f"  - {' | '.join(str(e)[:80] for e in ex)}\n"
                else:
                    section += f"  - {str(ex)[:120]}\n"

        pattern_descriptions.append(section)

    patterns_text = "\n".join(pattern_descriptions)

    return f"""## Auto-Skill-Builder: Repetitive Patterns Detected

I analyzed this session's transcript and found workflow patterns that repeated enough to be worth turning into skills.

{patterns_text}

## What To Do

For each pattern above:

1. **Ask the user first** - describe the pattern conversationally:
   "I noticed you did [specific description] {'{'}N{'}'} times this session. Want me to turn that into a skill you can invoke with /skill-name?"

2. **If approved**, create a skill at `~/.claude/skills/{{skill-name}}/SKILL.md`:
   - YAML frontmatter: name, description (include trigger phrases - be "pushy" so it actually fires), allowed-tools, argument-hint
   - Markdown body: step-by-step workflow in imperative form
   - Keep under 500 lines; use references/ for detailed content
   - Explain the WHY behind each step, not just the what
   - Follow the conventions from existing skills in ~/.claude/skills/

3. **Report what you built**: the /slash-command, what it does in one sentence, and the file path

4. **Update the history** in ~/.claude/auto-skill-builder.json:
   Add to the "history" array: {{"skill_name": "...", "skill_path": "...", "pattern_description": "...", "created_at": "<ISO timestamp>", "occurrences": N}}

5. **Skip if the user declines** - just acknowledge and move on.

After handling all patterns (or if user declines all), you can stop normally."""


def main():
    # Read hook input from stdin
    try:
        hook_input = json.loads(sys.stdin.read())
    except json.JSONDecodeError:
        # Invalid input - allow stop
        sys.exit(0)

    session_id = hook_input.get("session_id", "")
    transcript_path = hook_input.get("transcript_path", "")
    cwd = hook_input.get("cwd", os.getcwd())

    # Guard 1: Check config
    config = load_config()
    if not config.get("enabled", False):
        sys.exit(0)

    # Guard 2: Check ralph-loop
    if ralph_loop_active(cwd):
        sys.exit(0)

    # Guard 3: Check if already analyzed this session
    state_path = get_state_path(cwd, session_id)
    state = load_state(state_path)
    if state.get("session_id") == session_id and state.get("analyzed"):
        sys.exit(0)

    # Guard 4: Check transcript exists
    if not transcript_path or not os.path.exists(transcript_path):
        sys.exit(0)

    # Run transcript analysis
    try:
        analyze_script = os.path.join(SCRIPTS_DIR, "analyze_transcript.py")
        result = subprocess.run(
            [sys.executable, analyze_script, transcript_path, CONFIG_PATH],
            capture_output=True, text=True, timeout=20
        )
        if result.returncode != 0:
            sys.exit(0)
        analysis = json.loads(result.stdout)
    except (subprocess.TimeoutExpired, json.JSONDecodeError, FileNotFoundError):
        sys.exit(0)

    patterns = analysis.get("patterns_found", [])
    if not patterns:
        # No patterns found - save state so SessionEnd doesn't re-analyze
        save_state(state_path, {
            "session_id": session_id,
            "analyzed": True,
            "patterns_found": 0,
            "stop_hook_handled": True,
        })
        sys.exit(0)

    # Run existing skill check
    try:
        check_script = os.path.join(SCRIPTS_DIR, "check_existing_skills.py")
        result = subprocess.run(
            [sys.executable, check_script],
            input=json.dumps(patterns),
            capture_output=True, text=True, timeout=10
        )
        if result.returncode == 0:
            check_result = json.loads(result.stdout)
            novel_patterns = check_result.get("novel_patterns", patterns)
        else:
            novel_patterns = patterns
    except (subprocess.TimeoutExpired, json.JSONDecodeError, FileNotFoundError):
        novel_patterns = patterns

    if not novel_patterns:
        # All patterns covered by existing skills
        save_state(state_path, {
            "session_id": session_id,
            "analyzed": True,
            "patterns_found": len(patterns),
            "all_covered": True,
            "stop_hook_handled": True,
        })
        sys.exit(0)

    # Novel patterns found! Block the stop and inject instructions.
    save_state(state_path, {
        "session_id": session_id,
        "analyzed": True,
        "patterns_found": len(novel_patterns),
        "stop_hook_handled": True,
    })

    instructions = build_skill_instructions(novel_patterns)
    count = len(novel_patterns)

    output = {
        "decision": "block",
        "reason": instructions,
        "systemMessage": f"[Auto-Skill-Builder] Detected {count} repetitive workflow pattern{'s' if count > 1 else ''} not covered by existing skills. Please review and propose building skills before ending the session.",
    }

    print(json.dumps(output))
    sys.exit(0)


if __name__ == "__main__":
    main()
