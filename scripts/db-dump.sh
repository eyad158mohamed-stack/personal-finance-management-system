#!/bin/sh
# Runs inside the postgres:16 image; called by backup-db.ps1. Usage: db-dump.sh backup|restore FILE
set -eu
u="${PFMS_DATABASE_URL:?PFMS_DATABASE_URL missing in env file}"
# The app's URL uses the SQLAlchemy scheme postgresql+psycopg://; libpq wants postgresql://.
u="$(echo "$u" | sed 's#^postgresql+psycopg://#postgresql://#')"
file="/backup/$2"
case "$1" in
  backup)
    pg_dump --format=custom --no-owner --no-acl --file "$file" "$u"
    pg_restore --list "$file" > /dev/null  # the dump is readable
    ;;
  restore)
    # Refuse a database that already has the app's tables, so a restore never overwrites data.
    if [ "$(psql "$u" -tAc "select to_regclass('public.alembic_version') is not null")" = t ]; then
      echo "Target database is not empty; refusing to restore." >&2
      exit 3
    fi
    pg_restore --no-owner --no-acl --exit-on-error --dbname "$u" "$file"
    ;;
  *) echo "usage: db-dump.sh backup|restore FILE" >&2; exit 2 ;;
esac
