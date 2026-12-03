# Token and usage discipline
- Read only what the current phase needs (see CLAUDE.md table). Use `grep`/`ls` before opening files; open line ranges, not whole large files.
- Do not re-read files you just wrote. Do not print large outputs; pipe to `tail`/`head` or use `-q`.
- Run the narrowest test first; the full suite once per slice.
- Do not generate long explanations; reply with what changed, test status, next step.
- Do not spawn subagents unless a rule or the user asks; the reviewer agent runs once at phase end.
- Stop at a green commit when usage is high; update `docs/progress.md` first.
