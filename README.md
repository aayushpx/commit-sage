# Commit Sage

Commit Sage suggests conventional-commit-style messages by inspecting the current Git diff. It is a small, dependency-free Python CLI that helps you craft concise commit messages.

## Features

- Suggests a conventional commit type (`feat`, `fix`, `docs`, `refactor`, `test`, `chore`).
- Detects staged changes, falls back to unstaged changes, and includes untracked files when present.
- Prints a short subject line plus a brief summary (files changed and line counts).

## Requirements

- Python 3 (3.7+ recommended)
- Git installed and available on `PATH`

## Installation

No installation required. Clone this repository or copy `commit_sage.py` to your project.

Make the script executable (optional):

```bash
chmod +x commit_sage.py
```

Move it to a directory on your `PATH` if you want to run `commit_sage.py` from anywhere.

## Usage

Run in a Git repository. By default the script prefers staged changes; if none are staged it inspects unstaged changes and untracked files.

```bash
# Suggest a message (staged preferred)
python3 commit_sage.py

# Force using staged changes only
python3 commit_sage.py --staged
```

Example output:

```
feat(api): add new endpoint

Summary:
- Files changed: 3
- Lines added: 45, lines removed: 2

Changed files:
- src/api/handler.py (modified)
- src/api/schemas.py (added)
- tests/test_api.py (modified)
```

Copy the printed message and use it as your commit message, or edit it as needed.

## Error handling

- If not run inside a Git repository the script prints an error and exits.
- If `git` is not available the script prints an error and exits.
- If there are no changes (staged or unstaged) the script prints a helpful notice and exits.

## Development

The script uses only the Python standard library. To run tests or linters, add your preferred tools (not included).

## License

MIT-style: use and modify freely.
