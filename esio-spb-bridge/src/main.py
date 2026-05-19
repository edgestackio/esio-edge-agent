import sys
import getopt
from app.core.config import get_settings
from app.api import main
from app.core.helpers.logging_helpers import get_logger

log = get_logger(__name__)
log.info("Booting", service=get_settings().service_name)

if __name__ == "__main__":
    argv = sys.argv[1:]
    host = "0.0.0.0"
    port = 8001
    try:
        opts, _ = getopt.getopt(argv, "h:p:", ["host=", "port="])
    except getopt.GetoptError:
        sys.exit(2)
    for opt, arg in opts:
        if opt in ("-h", "--host"): host = arg
        elif opt in ("-p", "--port"): port = int(arg)
    main(host=host, port=port)
