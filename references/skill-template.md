# Skill Template & Conventions

Reference for auto-generated skills. Follow these conventions when building skills from detected patterns.

## SKILL.md Frontmatter

```yaml
---
name: skill-name-here
description: One paragraph describing what this skill does AND when to use it. Be "pushy" with trigger phrases - include synonyms and related contexts so the skill actually fires. Example: "Generate quick company research summaries. Use this whenever the user wants to research a company, look up a business, do competitive analysis, gather company intelligence, or needs a brief overview of any organization."
allowed-tools: Read, Write, Glob, Grep, WebSearch, WebFetch, AskUserQuestion
argument-hint: <company name, URL, or context>
---
```

### Key rules:
- **name**: kebab-case, action-oriented (e.g., `quick-research`, `batch-outreach`, `data-extract`)
- **description**: Include both WHAT it does and WHEN to use it. Add trigger phrases and synonyms. Claude under-triggers by default, so be explicit about contexts where this skill applies.
- **allowed-tools**: Only list tools the skill actually needs. Common sets:
  - Research skills: Read, Write, Glob, Grep, WebSearch, WebFetch, AskUserQuestion
  - File processing: Read, Write, Edit, Glob, Grep, Bash, AskUserQuestion
  - Outreach/messaging: Read, Write, Glob, Grep, AskUserQuestion
- **argument-hint**: Show what the user should pass after the slash command

## SKILL.md Body Structure

```markdown
# Skill Name — Brief Tagline

## Step 0: Load References (if needed)
Read silently: [list reference files]

## Step 1: Understand the Input
[What to ask the user or extract from arguments]

## Step 2-N: Core Workflow
[Step-by-step instructions in imperative form]

## Output Format
[What the final output looks like]
```

### Writing style:
- **Imperative form**: "Search for the company" not "You should search for"
- **Explain the why**: "Check the about page first because it has the most reliable company description" not "MUST check the about page first"
- **Keep under 500 lines** - use references/ for detailed content
- **No unnecessary MUSTs/NEVERs** - explain reasoning instead
- **Include examples** where they clarify expected output format

## Naming Conventions (from existing skills)

Joshua's existing skills follow these patterns:
- GTM domain: `gtm-{action}` (gtm-email, gtm-research, gtm-segment)
- Personal: `slingshot-dm`
- General: `{action-descriptor}` (quick-research, batch-process)

Match the domain if the pattern is GTM-related. Otherwise use descriptive action names.

## File Location

Skills go in: `~/.claude/skills/{skill-name}/SKILL.md`

If the skill needs reference files, create: `~/.claude/skills/{skill-name}/references/`
