# Create a handoff

Before ending a session, update `handoffs/current.md` with the current date,
files created or changed, checks performed with their results, unresolved
questions or permissions, and one concrete next task. Ensure the description
matches the files and running behavior that actually exist.

When work resumes, read `handoffs/current.md`, inspect every referenced file,
run `git status` when the project is a repository, and rerun the smallest
recorded verification command before editing. Record any mismatch between the
handoff and the observed project state.

