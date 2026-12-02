# Candidate B derives from the validated local runtime A; no dependency update.
FROM pfs-frontend:scrum30-7e9f9de
COPY --chown=node:node us20-version.txt /app/public/us20-version.txt
USER node
