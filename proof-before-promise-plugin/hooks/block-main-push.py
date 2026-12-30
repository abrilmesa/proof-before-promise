#!/usr/bin/env python3
"""PreToolUse guard for Bash: block pushes to main and commands that erase work or evidence.

The filename is historical (sessions snapshot hook paths at startup); the
guard now covers:

* any push that would update ``main`` or ``master`` (explicit refspec,
  ``HEAD`` or a bare ``git push`` while on main, ``--all``/``--mirror``);
* ``git reset --hard``, ``git clean -f``, discarding all changes with
  ``git checkout .`` / ``git restore .``, deleting main, and history rewrites;
* ``rm``/``mv``/``shred``/``truncate``/``find -delete`` touching the project
  root, an ancestor of it, ``.git/``, ``data/`` (evidence) or ``ledger/``;
* output redirection that would overwrite files in those directories.

Everything else — tests, scripts, commits, feature-branch pushes, cleaning
caches or scratch files — is allowed. Refusals explain why and what to do
instead. Commands are tokenized with ``shlex`` (quotes respected, heredoc
bodies ignored); ``bash -c``/``sh -c``/``eval`` payloads are inspected too.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

PROTECTED_DIRS = (".git", "data", "ledger")
PROTECTED_BRANCHES = {"main", "master"}
SEPARATORS = {";", "&&", "||", "|", "&", "|&"}
REDIRECTS = {">", ">>", ">|", "&>", "&>>"}
SHELLS = {"bash", "sh", "zsh"}
PREFIXES = {"sudo", "command", "nohup", "time", "builtin", "exec"}
DELETERS = {"rm", "rmdir", "shred", "truncate", "unlink", "srm"}
HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")


# --------------------------------------------------------------------------- parsing


def strip_heredocs(command: str) -> str:
    """Remove heredoc bodies so commit messages or scripts are not parsed as commands."""
    lines, output, terminator = command.split("\n"), [], None
    for line in lines:
        if terminator is not None:
            if line.strip() == terminator:
                terminator = None
            continue
        match = HEREDOC.search(line)
        output.append(HEREDOC.sub("", line) if match else line)
        if match:
            terminator = match.group(2)
    return "\n".join(output)


def tokenize(command: str) -> list[str]:
    """Split a shell command into words and operators, respecting quotes."""
    lexer = shlex.shlex(strip_heredocs(command).replace("\n", " ; "), posix=True, punctuation_chars=";&|<>")
    lexer.whitespace_split = True
    lexer.commenters = ""
    return list(lexer)


def segments(tokens: list[str]) -> list[list[str]]:
    """Group tokens into simple commands separated by shell operators."""
    groups, current = [], []
    for token in tokens:
        if token in SEPARATORS:
            if current:
                groups.append(current)
            current = []
        else:
            current.append(token)
    if current:
        groups.append(current)
    return groups


def strip_prefixes(words: list[str]) -> list[str]:
    """Drop ``VAR=value`` assignments and wrappers such as ``sudo`` or ``env``."""
    index = 0
    while index < len(words):
        word = words[index]
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", word) or word in PREFIXES:
            index += 1
        elif word == "env":
            index += 1
            while index < len(words) and (words[index].startswith("-") or "=" in words[index]):
                index += 1
        else:
            break
    return words[index:]


def split_redirects(words: list[str]) -> tuple[list[str], list[str]]:
    """Separate redirection targets from command words."""
    kept, targets, index = [], [], 0
    while index < len(words):
        word = words[index]
        if word in REDIRECTS or (word.isdigit() and index + 1 < len(words) and words[index + 1] in REDIRECTS):
            if word.isdigit():
                index += 1
            if index + 1 < len(words):
                targets.append(words[index + 1])
            index += 2
        elif word in {"<", "<<", "<<<"}:
            index += 2
        else:
            kept.append(word)
            index += 1
    return kept, targets


# --------------------------------------------------------------------------- paths


def resolve(path: str, cwd: Path) -> Path:
    expanded = os.path.expandvars(os.path.expanduser(path))
    return (cwd / expanded).resolve(strict=False) if not os.path.isabs(expanded) else Path(expanded).resolve(strict=False)


def is_root_or_ancestor(path: Path, root: Path) -> bool:
    return path == root or root.is_relative_to(path)


def protected_area(path: Path, root: Path) -> str | None:
    """Name the protected area a path falls in, if any."""
    if is_root_or_ancestor(path, root):
        return "the project root (or a directory containing it)"
    for name in PROTECTED_DIRS:
        if path == root / name or path.is_relative_to(root / name):
            return {".git": "the Git repository (.git/)", "data": "the evidence pack (data/)", "ledger": "the evidence ledger (ledger/)"}[name]
    return None


def target_area(target: str, cwd: Path, root: Path) -> str | None:
    """Check a literal path or a glob by the directory it expands within."""
    if any(ch in target for ch in "*?["):
        parent = resolve(os.path.dirname(target) or ".", cwd)
        area = protected_area(parent, root)
        if area and parent == root:
            return "every file in the project root"
        return area
    return protected_area(resolve(target, cwd), root)


# --------------------------------------------------------------------------- git rules


def current_branch(cwd: Path) -> str | None:
    try:
        result = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=cwd,
                                capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def git_parts(words: list[str], cwd: Path) -> tuple[str, list[str], Path]:
    """Return the git subcommand, its arguments, and the effective directory."""
    index = 1
    while index < len(words) and words[index].startswith("-"):
        if words[index] in {"-C", "-c", "--git-dir", "--work-tree"} and index + 1 < len(words):
            if words[index] == "-C":
                cwd = resolve(words[index + 1], cwd)
            index += 2
        else:
            index += 1
    if index >= len(words):
        return "", [], cwd
    return words[index], words[index + 1:], cwd


def push_target(refspec: str, branch: str | None) -> str:
    destination = refspec.lstrip("+").split(":")[-1]
    destination = destination.removeprefix("refs/heads/")
    return (branch or "") if destination == "HEAD" else destination


def check_push(args: list[str], cwd: Path) -> str | None:
    flags = [a for a in args if a.startswith("-")]
    positional = [a for a in args if not a.startswith("-")]
    if {"--all", "--mirror"} & set(flags):
        return "pushes every branch, including main"
    branch = current_branch(cwd)
    refspecs = positional[1:]
    if not refspecs:
        return "a bare `git push` from main would update main" if branch in PROTECTED_BRANCHES else None
    for refspec in refspecs:
        if push_target(refspec, branch) in PROTECTED_BRANCHES:
            return f"`{refspec}` would update {push_target(refspec, branch)}"
    return None


def check_git(words: list[str], cwd: Path, root: Path) -> str | None:
    sub, args, cwd = git_parts(words, cwd)
    joined = set(args)
    if sub == "push":
        reason = check_push(args, cwd)
        return f"Direct pushes to main/master are blocked: {reason}. Push a feature branch and open a reviewed pull request." if reason else None
    if sub == "reset" and "--hard" in joined:
        return "`git reset --hard` discards uncommitted work irrecoverably. Use `git stash` or `git reset --soft`/`--mixed` instead."
    if sub == "clean" and any(a == "--force" or re.match(r"^-[a-zA-Z]*f", a) for a in args):
        return "`git clean -f` permanently deletes untracked files. Run `git clean -n` to preview, then remove specific files."
    if sub == "checkout" and "." in joined:
        return "`git checkout .` discards every uncommitted change. Restore specific files instead."
    if sub == "restore" and "." in joined and not ("--staged" in joined and "--worktree" not in joined):
        return "`git restore .` discards every uncommitted change. Restore specific files instead."
    if sub == "branch" and {"-D", "-d", "--delete"} & joined and PROTECTED_BRANCHES & joined:
        return "Deleting main/master is blocked."
    if sub in {"filter-branch", "filter-repo"} or (sub == "reflog" and "expire" in joined) or (sub == "update-ref" and "-d" in joined):
        return f"`git {sub}` rewrites or deletes history and is blocked in this project."
    if sub == "rm" and "--cached" not in joined:
        for target in (a for a in args if not a.startswith("-")):
            area = target_area(target, cwd, root)
            if area:
                return f"`git rm {target}` would delete files in {area}."
    return None


# --------------------------------------------------------------------------- command rules


def check_file_command(words: list[str], cwd: Path, root: Path) -> str | None:
    name = os.path.basename(words[0])
    args = [a for a in words[1:] if not a.startswith("-")]
    if name in DELETERS or name == "mv":
        for target in args:
            area = target_area(target, cwd, root)
            if area:
                verb = "move" if name == "mv" else "delete"
                return f"`{name} {target}` would {verb} {area}. Evidence and repository files must not be erased; edit specific files instead."
    if name == "find" and ("-delete" in words or ("-exec" in words and any(os.path.basename(w) in DELETERS for w in words))):
        for start in [w for w in words[1:] if not w.startswith("-")][:1] or ["."]:
            area = target_area(start, cwd, root)
            if area:
                return f"`find ... -delete` over {area} would erase protected files."
    return None


def check_segment(words: list[str], cwd: Path, root: Path, depth: int) -> tuple[str | None, Path]:
    """Return a refusal reason (or None) and the working directory after the segment."""
    words, targets = split_redirects(strip_prefixes(words))
    for target in targets:
        area = target_area(target, cwd, root)
        if area and target not in {"/dev/null", "/dev/stderr", "/dev/stdout"}:
            return f"Redirecting output to `{target}` would overwrite files in {area}. Use the Edit tool for ledger changes; evidence files are read-only.", cwd
    if not words:
        return None, cwd
    name = os.path.basename(words[0])
    if name == "cd":
        return None, resolve(words[1], cwd) if len(words) > 1 else Path.home()
    if name in SHELLS and "-c" in words and depth < 3:
        index = words.index("-c")
        if index + 1 < len(words):
            return check_command(words[index + 1], cwd, root, depth + 1), cwd
    if name == "eval" and depth < 3:
        return check_command(" ".join(words[1:]), cwd, root, depth + 1), cwd
    if name == "git":
        return check_git(words, cwd, root), cwd
    return check_file_command(words, cwd, root), cwd


def fallback_reason(command: str) -> str | None:
    """Conservative pattern checks for commands shlex cannot parse."""
    patterns = (
        (r"\bgit\s+push\b[^;&|\n]*(?:^|[\s:+/])(?:main|master)(?:$|[\s;&|])", "it appears to push to main/master"),
        (r"\bgit\s+reset\s+[^;&|\n]*--hard", "it appears to run `git reset --hard`"),
        (r"\bgit\s+clean\s+[^;&|\n]*-[a-zA-Z]*f", "it appears to run `git clean -f`"),
        (r"\brm\s+[^;&|\n]*(?:\.git|\bdata\b|\bledger\b)", "it appears to delete protected files"),
    )
    for pattern, why in patterns:
        if re.search(pattern, command):
            return f"Could not parse this command safely and {why}. Rewrite it with balanced quotes."
    return None


def check_command(command: str, cwd: Path, root: Path, depth: int = 0) -> str | None:
    """Return why a Bash command is refused, or None if it is allowed."""
    try:
        tokens = tokenize(command)
    except ValueError:
        return fallback_reason(command)
    for words in segments(tokens):
        reason, cwd = check_segment(words, cwd, root, depth)
        if reason:
            return reason
    return None


# --------------------------------------------------------------------------- entry point


def project_root() -> Path:
    configured = os.environ.get("CLAUDE_PROJECT_DIR")
    return Path(configured).resolve() if configured else Path(__file__).resolve().parents[1]


def deny(reason: str) -> dict[str, Any]:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": f"ProofBeforePromise safety guard: {reason}",
        }
    }


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        return 0
    if not isinstance(payload, dict) or payload.get("tool_name", "Bash") != "Bash":
        return 0
    tool_input = payload.get("tool_input") or payload.get("toolInput") or {}
    command = str(tool_input.get("command") or tool_input.get("cmd") or "")
    root = project_root()
    cwd = Path(payload.get("cwd") or root).resolve()
    try:
        reason = check_command(command, cwd, root)
    except Exception as exc:  # A guard bug must refuse loudly, not silently allow.
        reason = f"internal guard error ({type(exc).__name__}: {exc}); command not checked"
    if reason:
        print(json.dumps(deny(reason)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
