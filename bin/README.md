# bin/

Shell scripts for the ESIO edge environment.

## prompt.sh

Interactive CLI prompt for local edge device management.

```bash
# Connect to default (localhost:8000)
bin/prompt.sh

# Connect to remote or different port
bin/prompt.sh --url http://192.168.1.10:8000
CORE_URL=http://localhost:8080 bin/prompt.sh
```

Once started, type `help` for all available commands.
