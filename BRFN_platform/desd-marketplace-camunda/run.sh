#!/usr/bin/env bash
# One-terminal runner for the DESD marketplace on local Camunda.
# Usage (from desd-marketplace-camunda):  ./run.sh
set -u
cd "$(dirname "$0")"

# 1. Activate the virtual environment
if [ -f ../../.venv/bin/activate ]; then
  source ../../.venv/bin/activate
elif [ -f .venv/bin/activate ]; then
  source .venv/bin/activate
fi

# 2. Check Camunda is running
if ! curl -sf http://localhost:8080/v2/topology > /dev/null; then
  echo "Camunda is not running on localhost:8080 - start Camunda first, then run ./run.sh again."
  exit 1
fi
echo "Camunda is running."

# 3. Deploy BPMN, forms and DMN
python cli.py deploy || exit 1

# 4. Start the workers in the background; their output goes to workers.log
export CAMUNDA_SDK_LOG_LEVEL=error
python main.py > workers.log 2>&1 &
WORKERS=$!
trap 'echo; echo "Stopping workers..."; kill $WORKERS 2>/dev/null; wait $WORKERS 2>/dev/null; exit 0' INT TERM EXIT
sleep 3
if ! kill -0 $WORKERS 2>/dev/null; then
  echo "Workers failed to start. Last lines of workers.log:"
  tail -n 20 workers.log
  exit 1
fi
echo "Workers running (log: workers.log)."
echo "Tasklist/Operate login on localhost: demo / demo"

# 5. Menu
while true; do
  echo
  echo "  1) New order - Alice, happy path        (PR001:2, PR005:1)"
  echo "  2) New order - guest, login required    (PR002:1)"
  echo "  3) New order - unavailable items        (PR003:1, PR007:5)"
  echo "  4) New order - for 'stock changed' test (PR007:1)"
  echo "  5) Set PR007 stock to 0  (use while test 4 waits at Review Order)"
  echo "  6) Show status (stock, orders, commission, outbox, audit)"
  echo "  7) Reset sandbox data"
  echo "  8) Show last 30 lines of workers.log"
  echo "  q) Quit (stops the workers)"
  read -r -p "Choose: " choice
  case "$choice" in
    1) python cli.py start --customer alice@example.com --basket PR001:2,PR005:1 ;;
    2) python cli.py start --guest --basket PR002:1 ;;
    3) python cli.py start --basket PR003:1,PR007:5 ;;
    4) python cli.py start --basket PR007:1 ;;
    5) python cli.py set-stock PR007 0 ;;
    6) python cli.py status ;;
    7) python cli.py reset-data ;;
    8) tail -n 30 workers.log ;;
    q|Q) break ;;
    *) echo "Unknown choice: $choice" ;;
  esac
done