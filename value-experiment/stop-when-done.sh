#!/bin/sh
# A Claude Code PostToolUse hook for the arms of experiments B and C: when the arm's `finish` tool
# has answered "done: …", the session is over. Without it the agent is asked once more, with the
# whole conversation, only to say that it is done.
if grep -q '"done: \|done: '; then
  printf '{"continue": false, "stopReason": "the task is finished"}\n'
fi
