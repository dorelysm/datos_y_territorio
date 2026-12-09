#!/bin/sh
# Crea la base de pruebas y activa PostGIS en ambas bases (solo corre en la primera inicialización del volumen).
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<-SQL
	CREATE DATABASE territorio_test OWNER "$POSTGRES_USER";
SQL
for db in "$POSTGRES_DB" territorio_test; do
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$db" -c "CREATE EXTENSION IF NOT EXISTS postgis;"
done
