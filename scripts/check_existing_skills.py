#!/usr/bin/env python3
"""
Existing skill coverage checker for auto-skill-builder.
Loads all installed skills, extracts keywords from their names and
descriptions, and determines if detected patterns are already covered.
"""

import json
import os
import re
import sys
import glob as glob_module


# Stopwords to exclude from keyword extraction
STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "in", "on", "at", "for",
    "to", "of", "and", "or", "use", "when", "this", "that", "with", "from",
    "by", "as", "it", "be", "has", "have", "had", "do", "does", "did",
    "will", "would", "should", "can", "could", "may", "might", "must",
    "shall", "not", "no", "but", "if", "then", "than", "so", "up", "out",
    "about", "into", "over", "after", "before", "between", "under",
    "through", "during", "without", "within", "along", "following",
    "across", "behind", "beyond", "plus", "except", "since", "until",
    "also", "just", "only", "very", "too", "quite", "rather", "enough",
    "even", "still", "already", "yet", "here", "there", "where",
    "skill", "invoke", "tool", "tools", "using", "used",
}


def parse_skill_frontmatter(filepath):
    """Parse YAML frontmatter from a SKILL.md file.
    Returns dict with name, description, and source path."""
    try:
        with open(filepath, 'r') as f:
            content = f.read()
    except (FileNotFoundError, PermissionError):
        return None

    # Check for YAML frontmatter
    if not content.startswith("---"):
        return None

    # Find closing ---
    end = content.find("---", 3)
    if end == -1:
        return None

    frontmatter = content[3:end].strip()
    result = {"path": filepath}

    for line in frontmatter.split("\n"):
        line = line.strip()
        if line.startswith("name:"):
            result["name"] = line[5:].strip().strip('"').strip("'")
        elif line.startswith("description:"):
            result["description"] = line[12:].strip().strip('"').strip("'")

    return result if "name" in result else None


def extract_keywords(text):
    """Extract meaningful keywords from text."""
    if not text:
        return set()
    words = re.findall(r'\b[a-zA-Z]{3,}\b', text.lower())
    return {w for w in words if w not in STOPWORDS}


def load_all_skills():
    """Load all installed skills from both ~/.claude/skills/ and plugins."""
    skills = []
    home = os.path.expanduser("~")

    # User skills
    skills_dir = os.path.join(home, ".claude", "skills")
    for skill_md in glob_module.glob(os.path.join(skills_dir, "*", "SKILL.md")):
        parsed = parse_skill_frontmatter(skill_md)
        if parsed:
            skills.append(parsed)

    # Plugin skills
    plugins_dir = os.path.join(home, ".claude", "plugins")
    for skill_md in glob_module.glob(os.path.join(plugins_dir, "**", "skills", "*", "SKILL.md"), recursive=True):
        parsed = parse_skill_frontmatter(skill_md)
        if parsed:
            skills.append(parsed)

    return skills


def build_coverage_index(skills):
    """Build a keyword index from all skills."""
    index = []
    for skill in skills:
        name_kw = extract_keywords(skill.get("name", "").replace("-", " "))
        desc_kw = extract_keywords(skill.get("description", ""))
        all_kw = name_kw | desc_kw
        index.append({
            "name": skill.get("name", ""),
            "description": skill.get("description", "")[:200],
            "keywords": all_kw,
            "path": skill.get("path", ""),
        })
    return index


def check_coverage(patterns, coverage_index, overlap_threshold=0.5):
    """Check if detected patterns are covered by existing skills.
    Returns (covered, novel) tuple of pattern lists."""
    covered = []
    novel = []

    for pattern in patterns:
        # Build keywords from the pattern
        pattern_text = f"{pattern.get('description', '')} {pattern.get('tool', '')} {pattern.get('action', '')}"
        pattern_kw = extract_keywords(pattern_text)

        # Also add the action sequence tool names as keywords
        if "action_sequence" in pattern:
            for step in pattern["action_sequence"]:
                tool = step.split(":")[0].lower()
                if tool not in {"read", "glob", "grep"}:
                    pattern_kw.add(tool)

        if not pattern_kw:
            novel.append(pattern)
            continue

        # Check against each skill
        best_overlap = 0
        best_skill = None

        for skill in coverage_index:
            if not skill["keywords"]:
                continue

            # Compute Jaccard-like overlap
            intersection = pattern_kw & skill["keywords"]
            # Use pattern keywords as denominator (how much of the pattern is covered)
            overlap = len(intersection) / len(pattern_kw) if pattern_kw else 0

            if overlap > best_overlap:
                best_overlap = overlap
                best_skill = skill["name"]

        if best_overlap >= overlap_threshold:
            pattern["covered_by"] = best_skill
            pattern["overlap_score"] = best_overlap
            covered.append(pattern)
        else:
            pattern["best_match"] = best_skill
            pattern["best_overlap"] = best_overlap
            novel.append(pattern)

    return covered, novel


def check(patterns, overlap_threshold=0.5):
    """Main entry point. Takes patterns list, returns novel (uncovered) patterns."""
    skills = load_all_skills()
    index = build_coverage_index(skills)
    covered, novel = check_coverage(patterns, index, overlap_threshold)
    return {
        "total_skills_loaded": len(skills),
        "covered_patterns": covered,
        "novel_patterns": novel,
    }


if __name__ == "__main__":
    # Read patterns from stdin or file argument
    if len(sys.argv) > 1:
        with open(sys.argv[1]) as f:
            patterns = json.load(f)
    else:
        patterns = json.load(sys.stdin)

    if isinstance(patterns, dict) and "patterns_found" in patterns:
        patterns = patterns["patterns_found"]

    result = check(patterns)
    print(json.dumps(result, indent=2))
