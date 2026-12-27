#!/usr/bin/env python
import os
import sys

if __name__ == "__main__":
    if sys.argv[1:2] == ["test"]:
        # A test command inside a live Web container must not write to the service metrics.
        os.environ.pop("PROMETHEUS_MULTIPROC_DIR", None)
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "campus_market.settings")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)
