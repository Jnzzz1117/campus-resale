#!/bin/sh
# Only clean the application's dedicated multiprocess directory at service startup.
if [ "${PROMETHEUS_MULTIPROC_DIR:-}" = /tmp/prometheus ]; then
    for metric_file in /tmp/prometheus/*.db; do
        if [ -f "$metric_file" ]; then rm -f -- "$metric_file"; fi
    done
fi
