#!/bin/sh
# Push this job's commits. Another job may push at the same moment, so try a few times.
for attempt in 1 2 3 4 5; do
  git pull --rebase --quiet origin main && git push --quiet origin HEAD:main && exit 0
  git rebase --abort 2>/dev/null
  sleep $((attempt * 5))
done
exit 1
