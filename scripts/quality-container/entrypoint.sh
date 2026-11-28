#!/bin/bash
set -euo pipefail

# Runtime networking consists of the container's loopback and the dedicated Unix socket.
socat TCP4-LISTEN:18731,bind=127.0.0.1,reuseaddr,fork UNIX-CONNECT:/relay/api.sock &
export HOME=/tmp/bench-home
export PI_CODING_AGENT_DIR="$HOME/.pi/agent"
export PYTHONDONTWRITEBYTECODE=1
mkdir -m 700 "$HOME"
python3 - <<'PY'
import socket
import time
from pathlib import Path
from benchcore.base import read_config
from benchcore.client import models
from urllib.error import HTTPError
from urllib.request import urlopen

assert {name for _, name in socket.if_nameindex()} == {'lo'}, 'unexpected network interface'
assert not (Path.home() / '.pi').exists(), 'Pi home was not empty'
for _ in range(50):
    try:
        with socket.create_connection(('127.0.0.1', 18731), timeout=0.2):
            break
    except OSError:
        time.sleep(0.1)
else:
    raise RuntimeError('Container relay did not start')
config = read_config()
model = config['model']['id']
if model not in models(config):
    raise RuntimeError(f'Configured model is not advertised through the relay: {model}')
try:
    with urlopen(config['model']['base_url'] + '/__isolation_check__', timeout=5):
        pass
except HTTPError as exc:
    if exc.code != 404:
        raise
else:
    raise RuntimeError('Relay allowed an unlisted path')
print(f'Isolation preflight passed; relay model: {model}', flush=True)
PY
node --version
pi --version
python3 bench.py pi-setup
if [[ "$1" == check ]]; then
    exit 0
fi
exec python3 bench.py run --skip-judge "$@"
