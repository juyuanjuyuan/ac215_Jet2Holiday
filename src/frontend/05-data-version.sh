#!/bin/sh
# nginx runs every executable /docker-entrypoint.d/*.sh at start: print the DATA_VERSION line like the other containers do.
echo "${DATA_VERSION_FRONTEND:-DATA_VERSION container=frontend (no line passed; start the stack with make run)}"
