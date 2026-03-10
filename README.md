# Auto-Skill-Builder

A Claude Code plugin that automatically detects repetitive workflow patterns in your sessions and converts them into reusable skills. It watches how you work, identifies repeated actions and sequences, and proposes building new `/slash-command` skills to automate them.

## Install

Clone this repo into your Claude Code plugins directory:

```bash
git clone https://github.com/joshuafryszer/auto-skill-builder.git ~/.claude/plugins/auto-skill-builder
```

## Usage

The plugin works in two ways:

### Automatic (hooks)

Once installed, it runs automatically at the end of each session. If it detects repeated patterns, it will propose building skills before the session closes.

Enable/disable with:

```
/auto-skill-builder on
/auto-skill-builder off
```

### Manual commands

| Command | Description |
|---------|-------------|
| `/auto-skill-builder status` | View current settings and skill-building history |
| `/auto-skill-builder analyze` | Manually trigger pattern analysis on the current session |
| `/auto-skill-builder config` | Interactively adjust detection thresholds |

## How it works

1. **Session hooks** fire when you end a Claude Code session
2. **Transcript analysis** parses your session's tool-use sequences and identifies repeated patterns (both single actions and multi-step workflows)
3. **Cross-session tracking** accumulates patterns across sessions within a configurable window (default: 14 days)
4. **Skill coverage check** compares detected patterns against your existing skills to avoid duplicates
5. **Skill generation** creates new skills at `~/.claude/skills/` following Claude Code's skill format

## Configuration

Settings are stored in `~/.claude/auto-skill-builder.json`:

| Setting | Default | Description |
|---------|---------|-------------|
| Threshold | 3 | How many times a pattern must repeat to trigger |
| Min sequence length | 3 | Minimum workflow steps for sequence patterns |
| Max patterns per session | 2 | Most skills to propose at once |
| Cross-session window | 14 days | How far back to look for patterns |

## Requirements

- Claude Code
- Python 3 (uses only stdlib — no external dependencies)
