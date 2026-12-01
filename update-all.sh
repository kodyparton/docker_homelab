#!/bin/bash
export PATH="/usr/local/bin:/opt/homebrew/bin:$PATH"

LOG_FILE="$HOME/Documents/docker/update.log"
echo "=== Docker update: $(date) ===" >> "$LOG_FILE"

find "$HOME/Documents/docker" -name "compose.yml" | while read compose_file; do
    dir=$(dirname "$compose_file")
    project=$(basename "$dir")
    echo "--- $project ---" >> "$LOG_FILE"
    # A DISABLED file marks a service that is switched off on purpose
    # (e.g. adguard/DISABLED). Don't bring it back up.
    if [ -f "$dir/DISABLED" ]; then
        echo "$project: SKIPPED (DISABLED file present)" >> "$LOG_FILE"
        continue
    fi
    if cd "$dir" && docker compose pull >> "$LOG_FILE" 2>&1 && docker compose up -d >> "$LOG_FILE" 2>&1; then
        echo "$project: OK" >> "$LOG_FILE"
    else
        echo "$project: FAILED" >> "$LOG_FILE"
    fi
done

# Each pull leaves the previous version behind as an untagged image, and
# Watchtower's cleanup only covers updates Watchtower made itself. These piled
# up to ~70 GB and filled the internal disk (2026-10-28).
echo "--- image prune ---" >> "$LOG_FILE"
docker image prune -f >> "$LOG_FILE" 2>&1

echo "=== Done ===" >> "$LOG_FILE"
