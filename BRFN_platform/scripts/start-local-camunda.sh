#!/bin/sh
# Alternative to `c8ctl cluster start` (used to test this repository): runs the Camunda 8.10
# distribution with in-memory H2 storage and an unprotected API on http://localhost:8080.
# Needs Java 21. Usage: CAMUNDA_HOME=/path/to/camunda-zeebe-8.10.x ./scripts/start-local-camunda.sh
set -e
cd "${CAMUNDA_HOME:?set CAMUNDA_HOME to the extracted camunda-zeebe-8.x folder}"
export SPRING_PROFILES_ACTIVE=rdbmsH2,insecure
export CAMUNDA_MODE=all-in-one
export CAMUNDA_SECURITY_AUTHENTICATION_UNPROTECTEDAPI=true
export CAMUNDA_SECURITY_AUTHORIZATIONS_ENABLED=false
export LOGGING_LEVEL_IO_CAMUNDA_DB_RDBMS=INFO
exec bin/camunda
