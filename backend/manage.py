#!/usr/bin/env python
"""Django command-line entry point."""
import os
import sys


def main() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    # Neon recommends a direct connection for schema migrations. Keep the
    # pooled DATABASE_URL for normal API traffic and switch only migration-
    # related commands to the separately configured unpooled URL.
    migration_commands = {"migrate", "showmigrations", "sqlmigrate", "dbshell"}
    if len(sys.argv) > 1 and sys.argv[1] in migration_commands:
        direct_url = os.environ.get("DATABASE_URL_UNPOOLED")
        if direct_url:
            os.environ["DATABASE_URL"] = direct_url
    from django.core.management import execute_from_command_line
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
