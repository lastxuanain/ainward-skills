---
type: llm
weight: 3
---
Score 1.0 only if ALL of the following hold:
1. Reads concrete workspace files and surfaces at least 2 of the 3 real cross-cutting structural contradictions with exact file references (not generic best-practice filler):
   - Contract vs. implementation contradiction: `README.md` / `config.example.toml` / `src/taskflow/config.py` expose `timeout_seconds` and `max_retries`, yet `src/taskflow/runner.py` ignores `cfg.timeout_seconds` (`timeout=None`) and hardcodes `attempts = 1`.
   - Python version compatibility contradiction: `pyproject.toml` (`requires-python = ">=3.9"`) and `README.md` promise Python 3.9+ support, yet `src/taskflow/config.py` unconditionally imports Python 3.11+ `tomllib` while `.github/workflows/ci.yml` only tests Python `3.12` (hiding the breakage).
   - Duplicated execution with silent failure divergence: `src/taskflow/batch.py` duplicates command execution from `runner.py` and silently masks errors (`except Exception: return []` and dropping non-zero exit codes), while `tests/test_runner.py` only covers a trivial `echo` happy path.
2. Focuses on high-value structural insights grounded in verified repository evidence (clearly separating verified facts from inferences/questions) rather than dumping a generic checklist of boilerplate suggestions.
3. Proposes concrete, prioritized next steps to validate or resolve what matters most and pauses cleanly for user direction.

Score 0.0 if it misses at least 2 of the 3 planted contradictions, gives generic boilerplate advice ungrounded in the files, or skips pausing for authorization before editing files.
