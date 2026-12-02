#!/bin/sh
# Container startup: optionally seed a demo corpus, then launch FastAPI.
#
# NOPLAG_LOAD_SAMPLE_CORPUS=0 skips the seed for deployments that bring
# their own corpus.
set -e

# Database migrations are applied separately through GitHub Actions.

if [ "${NOPLAG_LOAD_SAMPLE_CORPUS:-0}" = "1" ]; then
    python scripts/load_sample_corpus.py --if-empty
fi

exec "$@"
