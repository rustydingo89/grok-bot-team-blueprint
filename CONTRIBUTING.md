# Contributing

- `pip install -e '.[dev]'`, then `ruff check . && ruff format --check . && pytest`.
- Keep `kb` and `offload` standard-library only.
- Examples stay fictional. Never add real customer data, real bot transcripts, keys or
  personal contact details. Run `python tools/privacy_check.py` (with your own untracked
  `.privacy-terms` file) before opening a pull request.
- Playbook changes: keep chapters short and concrete; show a Cog & Crank example where it helps.
