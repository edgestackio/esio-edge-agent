"""
Main entry point for the esio-edge-core FastAPI application.

This module handles environment setup, database initialization,
migrations, optional dev seed data, and starts the API server.

CLI OPTIONS:
  --recreate, -r      Recreate database tables (drops and recreates)
  --migrate, -m       Run Alembic migrations on startup
  --seed, -s          Run dev seed data after DB init (never in prod)
  --host <host>, -h   Bind host (default: 0.0.0.0)
  --port <port>, -p   Bind port (default: 8000)

ENVIRONMENT VARIABLE EQUIVALENTS:
  RECREATE_DB=1       Same as --recreate
  RUN_MIGRATIONS=1    Same as --migrate
  RUN_SEED=1          Same as --seed
"""
import sys
import getopt

# config.py handles dotenv loading — import it first to ensure env vars are set
# before any other app module is imported.
from app.core.config import get_settings  # noqa: E402 (intentional early import)

from app.api import main
from app.core.db.migrations import run_migrations
from app.core.db.config import check_database_connection
from app.core.db.manager import migrate

from app.core.helpers.logging_helpers import get_logger
from app.core.version import VERSION

log = get_logger(__name__)

log.info("Booting", version=VERSION, service=get_settings().service_name, log_level=get_settings().log_level)


if __name__ == '__main__':
    argv = sys.argv[1:]
    try:
        opts, args = getopt.getopt(argv, "rmsh:p:", ["recreate", "migrate", "seed", "host=", "port=", "help"])
    except getopt.GetoptError:
        print('main.py --recreate --migrate --seed --host <host> --port <port> --help')
        sys.exit(2)

    recreate_db = False
    run_db_migrations = False
    run_seed = False
    host = "0.0.0.0"
    port = 8000

    for opt, arg in opts:
        if opt == '--help':
            print('main.py [OPTIONS]')
            print('Options:')
            print('  --recreate, -r      Recreate database tables (drops and recreates database)')
            print('  --migrate, -m       Run database migrations using Alembic')
            print('  --seed, -s          Run dev seed data after DB init (never in prod)')
            print('  --host <host>, -h   Host to bind to (default: 0.0.0.0)')
            print('  --port <port>, -p   Port to bind to (default: 8000)')
            print('  --help              Show this help message')
            print()
            print('Environment variables:')
            print('  APP_DB_URL          Database connection URL')
            print('  RECREATE_DB         Set to 1 to recreate database (alternative to --recreate)')
            print('  RUN_MIGRATIONS      Set to 1 to run migrations (alternative to --migrate)')
            print('  RUN_SEED            Set to 1 to run dev seed data (alternative to --seed)')
            sys.exit()
        elif opt in ("-r", "--recreate"):
            recreate_db = True
        elif opt in ("-m", "--migrate"):
            run_db_migrations = True
        elif opt in ("-s", "--seed"):
            run_seed = True
        elif opt in ("-h", "--host"):
            host = arg
        elif opt in ("-p", "--port"):
            port = int(arg)

    # Check for environment variables if not set via command line
    if not recreate_db:
        recreate_db = get_settings().recreate_db
        log.debug(f'RECREATE_DB: {recreate_db}')

    if not run_db_migrations:
        run_db_migrations = get_settings().run_migrations
        log.debug(f'RUN_MIGRATIONS: {run_db_migrations}')

    if not run_seed:
        run_seed = get_settings().run_seed
        log.debug(f'RUN_SEED: {run_seed}')

    # Database initialization
    if recreate_db:
        log.info("Recreating database and tables...")
        migrate(recreate_tables=True, run_migrations=False)
        log.info("Database recreated successfully")
    elif run_db_migrations:
        log.info("Running database migrations...")
        if check_database_connection():
            log.info("Database connection successful, running migrations...")
            migrate(recreate_tables=False, run_migrations=True)
            log.info("Migrations completed successfully")
        else:
            log.error("Database connection failed. Cannot run migrations.")
            sys.exit(1)
    else:
        # Just check database connection without running migrations
        if not check_database_connection():
            log.warning("Database connection failed. Consider running with --recreate for initial setup or --migrate for migrations")

    # Dev seed data (only when explicitly requested — never in production)
    if run_seed:
        log.info("Running dev seed data...")
        try:
            import asyncio
            from scripts.seed_dev import run_seed as seed_fn
            asyncio.run(seed_fn())
            log.info("Dev seed completed")
        except ImportError:
            log.warning("scripts/seed_dev.py not found — skipping seed")
        except Exception as e:
            log.warning(f"Seed failed (non-fatal): {e}")

    # Start the API server
    log.info("Starting API server", version=VERSION, host=host, port=port,
             service=get_settings().service_name)
    main(host=host, port=port)
