#!/usr/bin/env python3
"""
Transcript analysis engine for auto-skill-builder.
Parses JSONL transcripts, extracts tool-use patterns, and detects
repeated workflow sequences within and across sessions.
"""

import json
import os
import re
import sys
import glob as glob_module
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Tools that are too fundamental to count individually
FUNDAMENTAL_TOOLS = {"Read", "Glob", "Grep"}

# Tools to completely ignore (meta/system)
IGNORED_TOOLS = {"TaskCreate", "TaskUpdate", "TaskGet", "TaskList",
                 "AskUserQuestion", "EnterPlanMode", "ExitPlanMode",
                 "Skill", "TaskOutput", "TaskStop", "NotebookEdit"}


def normalize_action(tool_name, tool_input):
    """Normalize a tool use into an action signature tuple."""
    if tool_name in IGNORED_TOOLS:
        return None

    if tool_name == "Bash":
        cmd = tool_input.get("command", "")
        # Extract the primary command (first word/binary)
        cmd_parts = cmd.strip().split()
        if not cmd_parts:
            return None
        primary = cmd_parts[0]
        # Normalize common patterns
        if primary in ("python3", "python"):
            return ("Bash", "python", _extract_extension(cmd))
        elif primary == "git":
            subcmd = cmd_parts[1] if len(cmd_parts) > 1 else "unknown"
            return ("Bash", f"git-{subcmd}", "*")
        elif primary in ("npm", "npx", "yarn", "bun"):
            subcmd = cmd_parts[1] if len(cmd_parts) > 1 else "unknown"
            return ("Bash", f"{primary}-{subcmd}", "*")
        elif primary in ("curl", "wget"):
            return ("Bash", "http-request", "*")
        elif primary in ("mkdir", "cp", "mv", "rm", "chmod"):
            return ("Bash", f"fs-{primary}", "*")
        elif primary == "open":
            return ("Bash", "open", _extract_extension(cmd))
        else:
            return ("Bash", primary, _extract_extension(cmd))

    elif tool_name == "Write":
        fp = tool_input.get("file_path", "")
        ext = _get_extension(fp)
        return ("Write", "create", ext)

    elif tool_name == "Edit":
        fp = tool_input.get("file_path", "")
        ext = _get_extension(fp)
        return ("Edit", "modify", ext)

    elif tool_name == "WebSearch":
        query = tool_input.get("query", "")
        theme = _extract_search_theme(query)
        return ("WebSearch", "search", theme)

    elif tool_name == "WebFetch":
        url = tool_input.get("url", "")
        domain = _extract_domain(url)
        return ("WebFetch", "fetch", domain)

    elif tool_name in ("Read", "Glob", "Grep"):
        # Still normalize these for sequence detection, even though
        # they're excluded from single-action counting
        if tool_name == "Read":
            fp = tool_input.get("file_path", "")
            ext = _get_extension(fp)
            return ("Read", "read", ext)
        elif tool_name == "Glob":
            pattern = tool_input.get("pattern", "")
            return ("Glob", "search", _get_extension(pattern) or "*")
        elif tool_name == "Grep":
            return ("Grep", "search", tool_input.get("type", "*"))

    elif tool_name == "Task":
        subtype = tool_input.get("subagent_type", "unknown")
        return ("Task", subtype, "*")

    elif tool_name.startswith("mcp__"):
        # MCP tools - extract the service and operation
        parts = tool_name.split("__")
        service = parts[1] if len(parts) > 1 else "unknown"
        op = parts[2] if len(parts) > 2 else "unknown"
        return ("MCP", f"{service}-{op}", "*")

    else:
        return (tool_name, "use", "*")

    return None


def _extract_extension(cmd_string):
    """Extract file extension pattern from a command string."""
    ext_match = re.findall(r'\.\w{1,6}\b', cmd_string)
    if ext_match:
        return ext_match[-1]
    return "*"


def _get_extension(filepath):
    """Get extension from a file path."""
    if not filepath:
        return "*"
    ext = os.path.splitext(filepath)[1]
    return ext if ext else "*"


def _extract_search_theme(query):
    """Extract a generalized theme from a search query."""
    # Remove common filler words
    stopwords = {"the", "a", "an", "is", "are", "was", "were", "in", "on",
                 "at", "for", "to", "of", "and", "or", "how", "what", "why",
                 "who", "which", "with", "from", "this", "that"}
    words = [w.lower() for w in re.findall(r'\b[a-zA-Z]+\b', query)
             if w.lower() not in stopwords and len(w) > 2]
    # Return the top 2-3 keywords as the theme
    if len(words) <= 3:
        return "-".join(words) if words else "general"
    return "-".join(words[:3])


def _extract_domain(url):
    """Extract domain from a URL."""
    match = re.search(r'https?://([^/]+)', url)
    if match:
        domain = match.group(1)
        # Remove www prefix
        if domain.startswith("www."):
            domain = domain[4:]
        return domain
    return "*"


def parse_transcript(filepath):
    """Parse a JSONL transcript and extract ordered tool_use actions."""
    actions = []
    try:
        with open(filepath, 'r') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue

                if entry.get("type") != "assistant":
                    continue

                content = entry.get("message", {}).get("content", [])
                for block in content:
                    if block.get("type") != "tool_use":
                        continue

                    tool_name = block.get("name", "")
                    tool_input = block.get("input", {})
                    action = normalize_action(tool_name, tool_input)

                    if action is not None:
                        actions.append({
                            "signature": action,
                            "tool_name": tool_name,
                            "raw_input": _summarize_input(tool_name, tool_input),
                        })
    except (FileNotFoundError, PermissionError):
        pass

    return actions


def _summarize_input(tool_name, tool_input):
    """Create a brief human-readable summary of tool input."""
    if tool_name == "Bash":
        cmd = tool_input.get("command", "")
        return cmd[:120] + ("..." if len(cmd) > 120 else "")
    elif tool_name in ("Write", "Edit", "Read"):
        return tool_input.get("file_path", "")
    elif tool_name == "WebSearch":
        return tool_input.get("query", "")
    elif tool_name == "WebFetch":
        return tool_input.get("url", "")
    elif tool_name == "Glob":
        return tool_input.get("pattern", "")
    elif tool_name == "Grep":
        return tool_input.get("pattern", "")
    elif tool_name == "Task":
        desc = tool_input.get("description", "")
        return desc[:100]
    else:
        return str(tool_input)[:100]


def detect_single_action_patterns(actions, threshold=3):
    """Find individual actions that repeat above the threshold.
    Excludes fundamental tools (Read, Glob, Grep) from standalone counting."""
    sig_counts = Counter()
    sig_examples = defaultdict(list)

    for action in actions:
        sig = action["signature"]
        tool_name = sig[0]
        if tool_name in FUNDAMENTAL_TOOLS:
            continue

        sig_key = f"{sig[0]}:{sig[1]}:{sig[2]}"
        sig_counts[sig_key] += 1
        if len(sig_examples[sig_key]) < 3:
            sig_examples[sig_key].append(action["raw_input"])

    patterns = []
    for sig_key, count in sig_counts.items():
        if count >= threshold:
            parts = sig_key.split(":")
            patterns.append({
                "type": "single_action",
                "pattern_id": sig_key.replace(":", "-").lower(),
                "tool": parts[0],
                "action": parts[1],
                "target": parts[2],
                "description": f"Repeated {parts[0]} {parts[1]} ({parts[2]}) - {count} times",
                "occurrences": count,
                "examples": sig_examples[sig_key],
            })

    return sorted(patterns, key=lambda p: p["occurrences"], reverse=True)


def detect_sequence_patterns(actions, min_length=3, threshold=3):
    """Find repeated sequences of tool uses (workflow patterns).
    Uses a simplified approach: normalize action sequences and find
    repeated subsequences."""
    if len(actions) < min_length:
        return []

    # Create sequence of simplified signatures (tool_name, action_type)
    sig_seq = [(a["signature"][0], a["signature"][1]) for a in actions]

    # Sliding window: find all subsequences of length min_length to min_length+3
    subseq_counts = Counter()
    subseq_examples = defaultdict(list)

    for window_size in range(min_length, min(min_length + 4, len(sig_seq) + 1)):
        for i in range(len(sig_seq) - window_size + 1):
            subseq = tuple(sig_seq[i:i + window_size])

            # Skip if the subsequence is all the same tool (boring repetition)
            if len(set(subseq)) == 1:
                continue

            subseq_key = " -> ".join(f"{s[0]}:{s[1]}" for s in subseq)
            subseq_counts[subseq_key] += 1

            if len(subseq_examples[subseq_key]) < 2:
                example_actions = actions[i:i + window_size]
                subseq_examples[subseq_key].append(
                    [a["raw_input"] for a in example_actions]
                )

    # Filter to sequences appearing >= threshold times
    # Also deduplicate: if a longer sequence contains a shorter one
    # and both meet threshold, prefer the longer one
    candidates = {k: v for k, v in subseq_counts.items() if v >= threshold}

    # Remove shorter subsequences that are fully contained in longer ones
    keys_to_remove = set()
    sorted_keys = sorted(candidates.keys(), key=lambda k: len(k.split(" -> ")), reverse=True)
    for i, long_key in enumerate(sorted_keys):
        for short_key in sorted_keys[i + 1:]:
            if short_key in long_key and candidates.get(short_key, 0) <= candidates.get(long_key, 0):
                keys_to_remove.add(short_key)

    patterns = []
    for subseq_key, count in candidates.items():
        if subseq_key in keys_to_remove:
            continue

        steps = subseq_key.split(" -> ")
        tool_names = [s.split(":")[0] for s in steps]

        patterns.append({
            "type": "sequence",
            "pattern_id": "-".join(tool_names).lower() + "-workflow",
            "action_sequence": steps,
            "description": f"Workflow: {' -> '.join(tool_names)} ({count} times)",
            "occurrences": count,
            "examples": subseq_examples[subseq_key],
        })

    return sorted(patterns, key=lambda p: p["occurrences"], reverse=True)


def get_project_transcripts(transcript_path, cross_session_window_days=14):
    """Find other session transcripts in the same project directory."""
    transcript_dir = os.path.dirname(transcript_path)
    if not transcript_dir:
        return []

    cutoff = datetime.now(timezone.utc) - timedelta(days=cross_session_window_days)
    transcripts = []

    for f in glob_module.glob(os.path.join(transcript_dir, "*.jsonl")):
        # Skip agent transcripts (subagent files)
        basename = os.path.basename(f)
        if basename.startswith("agent-"):
            continue
        # Skip the current transcript
        if os.path.abspath(f) == os.path.abspath(transcript_path):
            continue
        # Check modification time
        try:
            mtime = datetime.fromtimestamp(os.path.getmtime(f), tz=timezone.utc)
            if mtime >= cutoff:
                transcripts.append(f)
        except OSError:
            continue

    return transcripts


def load_pattern_log(log_path):
    """Load the cross-session pattern accumulation log."""
    if not os.path.exists(log_path):
        return {"patterns": {}, "last_updated": None}
    try:
        with open(log_path, 'r') as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {"patterns": {}, "last_updated": None}


def save_pattern_log(log_path, log_data):
    """Save the cross-session pattern accumulation log."""
    log_data["last_updated"] = datetime.now(timezone.utc).isoformat()
    try:
        with open(log_path, 'w') as f:
            json.dump(log_data, f, indent=2)
    except OSError:
        pass


def expire_old_patterns(log_data, window_days=14):
    """Remove pattern entries older than the window."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=window_days)).isoformat()
    expired = []
    for pattern_id, entries in log_data.get("patterns", {}).items():
        log_data["patterns"][pattern_id] = [
            e for e in entries if e.get("timestamp", "") >= cutoff
        ]
        if not log_data["patterns"][pattern_id]:
            expired.append(pattern_id)
    for pid in expired:
        del log_data["patterns"][pid]
    return log_data


def analyze(transcript_path, config=None):
    """Main analysis function. Returns detected patterns."""
    if config is None:
        config = {
            "threshold": 3,
            "min_sequence_length": 3,
            "max_patterns_per_session": 2,
            "cross_session_window_days": 14,
            "excluded_patterns": [],
        }

    threshold = config.get("threshold", 3)
    min_seq = config.get("min_sequence_length", 3)
    max_patterns = config.get("max_patterns_per_session", 2)
    window_days = config.get("cross_session_window_days", 14)
    excluded = set(config.get("excluded_patterns", []))

    # Parse current session
    current_actions = parse_transcript(transcript_path)

    if not current_actions:
        return {"patterns_found": [], "session_action_count": 0}

    # Detect patterns in current session
    single_patterns = detect_single_action_patterns(current_actions, threshold)
    sequence_patterns = detect_sequence_patterns(current_actions, min_seq, threshold)

    # Cross-session analysis
    pattern_log_path = os.path.expanduser("~/.claude/auto-skill-builder-patterns.json")
    log_data = load_pattern_log(pattern_log_path)
    log_data = expire_old_patterns(log_data, window_days)

    # Also scan recent transcripts for additional pattern counts
    cross_session_transcripts = get_project_transcripts(transcript_path, window_days)

    # For patterns that didn't meet threshold in current session alone,
    # check cross-session accumulation
    all_single = detect_single_action_patterns(current_actions, threshold=1)
    all_sequences = detect_sequence_patterns(current_actions, min_seq, threshold=1)

    # Merge with accumulated pattern log
    now_iso = datetime.now(timezone.utc).isoformat()
    for pattern in all_single + all_sequences:
        pid = pattern["pattern_id"]
        if pid not in log_data.get("patterns", {}):
            log_data.setdefault("patterns", {})[pid] = []
        log_data["patterns"][pid].append({
            "timestamp": now_iso,
            "occurrences": pattern["occurrences"],
            "transcript": os.path.basename(transcript_path),
        })

    # Calculate total cross-session occurrences
    cross_session_patterns = []
    for pattern in all_single + all_sequences:
        pid = pattern["pattern_id"]
        total = sum(
            e.get("occurrences", 0)
            for e in log_data.get("patterns", {}).get(pid, [])
        )
        if total >= threshold and pattern["occurrences"] < threshold:
            # This pattern only qualifies via cross-session accumulation
            pattern["occurrences_total"] = total
            pattern["cross_session"] = True
            cross_session_patterns.append(pattern)

    # Combine: patterns meeting threshold in-session + cross-session qualifiers
    all_patterns = single_patterns + sequence_patterns + cross_session_patterns

    # Remove excluded patterns
    all_patterns = [p for p in all_patterns if p["pattern_id"] not in excluded]

    # Deduplicate by pattern_id
    seen = set()
    deduped = []
    for p in all_patterns:
        if p["pattern_id"] not in seen:
            seen.add(p["pattern_id"])
            deduped.append(p)

    # Prefer sequence patterns over single-action patterns
    deduped.sort(key=lambda p: (p["type"] == "sequence", p["occurrences"]), reverse=True)

    # Limit to max patterns per session
    final_patterns = deduped[:max_patterns]

    # Save updated pattern log
    save_pattern_log(pattern_log_path, log_data)

    return {
        "patterns_found": final_patterns,
        "session_action_count": len(current_actions),
        "cross_session_transcripts_scanned": len(cross_session_transcripts),
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: analyze_transcript.py <transcript.jsonl> [config.json]", file=sys.stderr)
        sys.exit(1)

    transcript_file = sys.argv[1]
    config_data = None

    if len(sys.argv) > 2:
        try:
            with open(sys.argv[2]) as f:
                config_data = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            pass

    result = analyze(transcript_file, config_data)
    print(json.dumps(result, indent=2))
