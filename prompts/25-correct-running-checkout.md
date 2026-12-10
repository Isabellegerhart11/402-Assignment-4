# Correct the running checkout

## User request

> There is no visible "remove" button anywhere.

## Finding and action

- Confirmed that port 5175 and port 8010 were both serving the older duplicate
  project at `/Users/isabellegerhart/ETI 402 Assignments/Assignment 4`.
- Confirmed that the Remove controls exist in the current Git-tracked project at
  `/Users/isabellegerhart/Documents/ChatGPT/ETI 402 Assignment 4`.
- Updated every runnable README command to use the Git-tracked project path.
- Reused the approved existing frontend dependency environment through a local,
  Git-ignored `frontend/node_modules` link; no package or manifest changed.
- Kept the old running services untouched so their inherited OpenAI credential
  was not silently lost. The student must restart both services from the tracked
  folder in the terminals that already own their environment variables.
