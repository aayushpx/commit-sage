#!/usr/bin/env python3
"""
Commit Sage: Suggest conventional-commit-style messages from the current git diff.

Usage: run this script in a git repository. It will inspect staged changes
if present, otherwise unstaged changes, and print a suggested commit message.

No external dependencies; uses only the Python standard library.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from typing import Dict, List, Optional, Tuple


def run_git(args: List[str]) -> Tuple[int, str, str]:
	try:
		proc = subprocess.run(["git"] + args, capture_output=True, text=True, check=False)
		return proc.returncode, proc.stdout, proc.stderr
	except FileNotFoundError:
		print("Error: `git` is not installed or not on PATH.", file=sys.stderr)
		sys.exit(2)


def inside_git_repo() -> bool:
	code, out, err = run_git(["rev-parse", "--is-inside-work-tree"])  # prints 'true' or 'false'
	return code == 0 and out.strip() == "true"


def get_diff(use_cached: bool) -> str:
	args = ["diff", "--no-color", "-U0"]
	if use_cached:
		args.insert(1, "--cached")
	code, out, err = run_git(args)
	if code != 0:
		# If git diff failed, return empty
		return ""
	return out


def get_name_status(use_cached: bool) -> List[str]:
	# Use git diff for modifications and additions/deletions. Also include
	# untracked files when checking unstaged changes so new files are suggested.
	args = ["diff", "--name-status"]
	if use_cached:
		args.insert(1, "--cached")
	code, out, err = run_git(args)
	lines: List[str] = []
	if code == 0 and out:
		lines.extend([l for l in out.splitlines() if l.strip()])

	# If not using cached (i.e. checking working tree), include untracked files
	if not use_cached:
		code2, out2, err2 = run_git(["ls-files", "--others", "--exclude-standard"])  # untracked files
		if code2 == 0 and out2:
			for l in out2.splitlines():
				if l.strip():
					# Represent untracked like porcelain: use '??' status
					lines.append(f"??\t{l}")

	return lines


def pick_scope(file_paths: List[str]) -> Optional[str]:
	if not file_paths:
		return None
	# If all files are under the same top-level directory, use that as scope
	tops = {p.split(os.sep)[0] for p in file_paths}
	if len(tops) == 1:
		return next(iter(tops))
	# If only one file changed, use filename without extension
	if len(file_paths) == 1:
		base = os.path.basename(file_paths[0])
		return os.path.splitext(base)[0]
	return None


def analyze_diff(diff_text: str) -> Dict[str, int]:
	counts = Counter()
	added_lines = []
	removed_lines = []
	for line in diff_text.splitlines():
		if line.startswith('+++') or line.startswith('---'):
			continue
		if line.startswith('+') and not line.startswith('+++'):
			counts['added'] += 1
			added_lines.append(line[1:].strip())
		elif line.startswith('-') and not line.startswith('---'):
			counts['removed'] += 1
			removed_lines.append(line[1:].strip())
	counts['files'] = len(re.findall(r'^diff --git a/(.+?) b/', diff_text, flags=re.M))
	# heuristics keywords
	kw_text = '\n'.join(added_lines + removed_lines).lower()
	if any(k in kw_text for k in ('fix', 'bug', 'bugfix', 'repair')):
		counts['hints_fix'] = 1
	if any(k in kw_text for k in ('feature', 'add ', 'implements', 'introduce')):
		counts['hints_feat'] = 1
	if any(k in kw_text for k in ('todo', 'refactor', 'cleanup', 'rename', 'remove')):
		counts['hints_refactor'] = 1
	if any(k in kw_text for k in ('docs', 'readme', '.md', 'documentation')):
		counts['hints_docs'] = 1
	# detect presence of test files
	if re.search(r'(^|\n)(def |class |function )', kw_text):
		counts['code_like'] = 1
	return counts


def infer_type(files: List[str], name_status_lines: List[str], diff_text: str) -> str:
	# quick checks
	lowered = [f.lower() for f in files]
	if any(p.endswith('.md') or p.startswith('docs' + os.sep) or 'readme' in p for p in lowered):
		return 'docs'
	if any(p.startswith('test') or os.sep + 'test' + os.sep in p or p.startswith('tests' + os.sep) for p in lowered):
		return 'test'

	stats = analyze_diff(diff_text)
	if stats.get('hints_fix'):
		return 'fix'
	if stats.get('hints_feat') and stats.get('added', 0) > stats.get('removed', 0):
		return 'feat'
	if stats.get('hints_refactor') or (stats.get('removed', 0) > stats.get('added', 0) and stats.get('code_like')):
		return 'refactor'
	# Check name-status for deletions
	for line in name_status_lines:
		if line.startswith('D'):
			return 'chore'
	# default
	return 'chore'


def summarize_files(name_status_lines: List[str]) -> Tuple[List[str], Dict[str, str]]:
	files: List[str] = []
	status_map: Dict[str, str] = {}
	for line in name_status_lines:
		parts = line.split('\t')
		if not parts:
			continue
		status = parts[0]
		if status.startswith('R') and len(parts) >= 3:
			# rename: R100\told\tnew
			new = parts[-1]
			files.append(new)
			status_map[new] = 'renamed'
		elif len(parts) >= 2:
			path = parts[1]
			files.append(path)
			status_map[path] = {
				'A': 'added',
				'M': 'modified',
				'D': 'deleted',
			}.get(status[0], 'modified')
	# dedupe while preserving order
	seen = set()
	uniq_files = []
	for p in files:
		if p not in seen:
			seen.add(p)
			uniq_files.append(p)
	return uniq_files, status_map


def build_message(suggest_type: str, scope: Optional[str], files: List[str], status_map: Dict[str, str], diff_text: str) -> str:
	scope_part = f"({scope})" if scope else ""
	# Create a short subject
	if suggest_type == 'docs':
		subject = f"docs{scope_part}: update documentation"
	elif suggest_type == 'test':
		subject = f"test{scope_part}: add/modify tests"
	elif suggest_type == 'fix':
		subject = f"fix{scope_part}: fix issue in {files[0] if files else 'code'}"
	elif suggest_type == 'feat':
		subject = f"feat{scope_part}: add feature related to {files[0] if files else 'code'}"
	elif suggest_type == 'refactor':
		subject = f"refactor{scope_part}: code cleanup and improvements"
	else:
		subject = f"chore{scope_part}: project maintenance"

	# Build body with changed files and brief stats
	counts = analyze_diff(diff_text)
	added = counts.get('added', 0)
	removed = counts.get('removed', 0)
	files_list = '\n'.join(f"- {p} ({status_map.get(p,'modified')})" for p in files[:20])
	body_lines = [
		subject,
		"",
		"Summary:",
		f"- Files changed: {len(files)}",
		f"- Lines added: {added}, lines removed: {removed}",
		"",
		"Changed files:",
		files_list or "- (no file list available)",
	]

	# Keep the message concise but useful
	return "\n".join(body_lines)


def main(argv: Optional[List[str]] = None) -> int:
	parser = argparse.ArgumentParser(description='Commit Sage — suggest conventional commit messages from git diff')
	parser.add_argument('--staged', '-s', action='store_true', help='Prefer staged changes (default: staged if present, else unstaged)')
	args = parser.parse_args(argv)

	if not inside_git_repo():
		print('Error: current directory is not a Git repository.', file=sys.stderr)
		return 3

	# Decide whether to use staged diff. If --staged passed, use staged only.
	# Otherwise, prefer staged if there are staged changes.
	staged_list = get_name_status(use_cached=True)
	unstaged_list = get_name_status(use_cached=False)

	use_cached = args.staged or bool(staged_list)
	name_status = staged_list if use_cached else unstaged_list

	if not name_status:
		print('No changes detected (staged or unstaged). Nothing to suggest.', file=sys.stderr)
		return 0

	files, status_map = summarize_files(name_status)
	diff_text = get_diff(use_cached=use_cached)

	commit_type = infer_type(files, name_status, diff_text)
	scope = pick_scope(files)
	message = build_message(commit_type, scope, files, status_map, diff_text)

	print(message)
	return 0


if __name__ == '__main__':
	raise SystemExit(main())

