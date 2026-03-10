---
name: auto-skill-builder
description: Manage the auto-skill-builder system that detects repetitive workflow patterns and builds new skills. Use when the user asks about auto-skill-builder, wants to enable/disable automatic skill detection, check status, view skill-building history, manually trigger analysis, configure thresholds, or mentions repetitive work patterns they want automated. Also triggers when the user starts a new session and there are pending patterns from a previous hard-exited session (check ~/.claude/auto-skill-builder-pending.json).
allowed-tools: Read, Write, Glob, Grep, Bash, AskUserQuestion
argument-hint: [on|off|status|analyze|config]
---

# Auto-Skill-Builder

Manages automatic detection of repetitive workflow patterns and skill generation.

## Step 0: Check for Pending Patterns

Before anything else, check if there are pending patterns from a previous session:

```
Read ~/.claude/auto-skill-builder-pending.json
```

If it exists and has patterns, present them to the user:
"I found workflow patterns from your last session that look like they could be skills. Want me to build them?"

For each pending pattern, follow the skill-building flow in Step 4.

After processing (or if user declines), delete the pending file.

---

## Step 1: Parse Arguments

Based on the argument provided:

- **No argument or "status"**: Go to Step 2
- **"on"**: Set `enabled: true` in `~/.claude/auto-skill-builder.json`, confirm to user
- **"off"**: Set `enabled: false` in `~/.claude/auto-skill-builder.json`, confirm to user
- **"analyze"**: Go to Step 3
- **"config"**: Go to Step 5

---

## Step 2: Show Status

Read `~/.claude/auto-skill-builder.json` and display:

- Enabled/disabled status
- Current threshold (how many repetitions trigger skill building)
- Cross-session window (how many days of history are tracked)
- Last 5 skills built (from history array) with their names, dates, and trigger patterns
- Whether any pending patterns exist from previous sessions

---

## Step 3: Manual Analysis

Manually trigger transcript analysis on the current session:

1. Find the current session's transcript file in `~/.claude/projects/`
2. Run the analysis:
   ```bash
   python3 ~/.claude/plugins/marketplaces/claude-plugins-official/plugins/auto-skill-builder/scripts/analyze_transcript.py <transcript_path> ~/.claude/auto-skill-builder.json
   ```
3. If patterns found, run the skill check:
   ```bash
   echo '<patterns_json>' | python3 ~/.claude/plugins/marketplaces/claude-plugins-official/plugins/auto-skill-builder/scripts/check_existing_skills.py
   ```
4. Report findings to the user
5. If novel patterns found, go to Step 4

---

## Step 4: Build Skills from Patterns

For each detected pattern:

1. Describe the pattern conversationally: "I noticed you did [X] {N} times. Want me to turn that into a /skill-name skill?"

2. If approved, read the skill template:
   ```
   Read ~/.claude/plugins/marketplaces/claude-plugins-official/plugins/auto-skill-builder/references/skill-template.md
   ```

3. Create the skill at `~/.claude/skills/{skill-name}/SKILL.md` following the template conventions:
   - Pushy description with trigger phrases
   - Imperative form instructions
   - Explain the why behind each step
   - Keep under 500 lines

4. Report what was built:
   - The `/slash-command`
   - What it does (one sentence)
   - The file path

5. Update history in `~/.claude/auto-skill-builder.json`

---

## Step 5: Interactive Configuration

Use AskUserQuestion to configure settings:

- **Threshold**: How many times a pattern must repeat (default: 3)
- **Min sequence length**: Minimum workflow steps (default: 3)
- **Max patterns per session**: Most skills to propose at once (default: 2)
- **Cross-session window**: Days of history to track (default: 14)
- **Excluded patterns**: Pattern IDs to never trigger on

Update `~/.claude/auto-skill-builder.json` with the new values.
