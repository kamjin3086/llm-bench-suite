#!/usr/bin/env python3
"""Run the quality suite in a disposable rootless Podman container."""
import argparse
import datetime
import http.client
import json
import os
import shutil
import socketserver
import stat
import subprocess
import sys
import tempfile
import threading
import uuid
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchcore.base import ROOT, load_json, read_config, safe_id, save_json
from benchcore.repeats import assign, matches_model, validate_spec
from benchcore.client import model_id

IMAGE = 'localhost/llm-bench-quality:pi-1.5.2'
BUILD_CONTEXT = ROOT / 'scripts/quality-container'
TOOL_BRIDGE = ROOT / 'scripts/tool_eval_bridge.py'
MAX_REQUEST = 16 * 1024 * 1024


def local_endpoint(url):
    endpoint = urlsplit(url)
    if (endpoint.scheme not in ('http', 'https')
            or endpoint.hostname not in ('localhost', '127.0.0.1', '::1')
            or endpoint.username is not None or endpoint.query or endpoint.fragment):
        raise ValueError('Isolated quality requires a loopback model.base_url without credentials, query or fragment')
    return endpoint


def relay_handler(endpoint, api_key, timeout, *, server_defaults=False):
    class Handler(BaseHTTPRequestHandler):
        timeout = 15  # Bound reads from the container, independently of inference time.

        def log_message(self, *_):
            pass

        def do_GET(self):
            self.forward('/models' if self.path == '/v1/models' else None)

        def do_POST(self):
            self.forward('/chat/completions' if self.path == '/v1/chat/completions' else None)

        def forward(self, path):
            if path is None:
                self.send_error(404)
                return
            body = None
            headers = {}
            if api_key:
                headers['Authorization'] = 'Bearer ' + api_key
            if self.command == 'POST':
                lengths = self.headers.get_all('Content-Length', [])
                if self.headers.get('Transfer-Encoding') or len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdigit() or len(lengths[0]) > 9:
                    self.send_error(400, 'Expected a single Content-Length')
                    return
                length = int(lengths[0])
                if not 0 < length <= MAX_REQUEST:
                    self.send_error(413)
                    return
                body = self.rfile.read(length)
                if len(body) != length:
                    self.send_error(400)
                    return
                if server_defaults:
                    try:
                        payload = json.loads(body)
                        if not isinstance(payload, dict):
                            raise ValueError('expected a JSON object')
                        for key in ('temperature', 'top_p', 'top_k', 'min_p'):
                            payload.pop(key, None)
                        body = json.dumps(payload, ensure_ascii=False).encode()
                    except (ValueError, RecursionError):
                        self.send_error(400, 'Invalid completion payload')
                        return
                headers['Content-Type'] = 'application/json'
            conn = (http.client.HTTPSConnection if endpoint.scheme == 'https' else http.client.HTTPConnection)(
                endpoint.hostname, endpoint.port, timeout=timeout)
            try:
                try:
                    conn.request(self.command, endpoint.path.rstrip('/') + path, body, headers)
                    response = conn.getresponse()
                except (OSError, http.client.HTTPException):
                    self.send_error(502, 'Model endpoint unavailable')
                    return
                if 300 <= response.status < 400:
                    self.send_error(502, 'Model endpoint redirects are not allowed')
                    return
                self.send_response(response.status)
                self.send_header('Content-Type', response.getheader('Content-Type', 'application/json'))
                self.send_header('Connection', 'close')
                self.end_headers()
                while chunk := response.read1(65536):
                    self.wfile.write(chunk)
            except (OSError, http.client.HTTPException):
                pass  # Client disconnected or upstream closed mid-stream.
            finally:
                conn.close()

    return Handler


class Relay(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True
    slots = threading.BoundedSemaphore(4)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


@contextmanager
def model_relay(directory, config):
    socket_path = directory / 'api.sock'
    model = config['model']
    generation = config['generation']
    handler = relay_handler(local_endpoint(model['base_url']), model.get('api_key'),
                            max(generation['timeout_seconds'], config['agent']['timeout_seconds']),
                            server_defaults=generation.get('sampling_policy') == 'server-defaults')
    with Relay(str(socket_path), handler) as server:
        socket_path.chmod(0o600)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield
        finally:
            server.shutdown()
            thread.join()


def stage_project(directory, config):
    # Copy the current content of tracked inputs only, never cached files or a local .env.
    listing = subprocess.check_output(
        ['git', 'ls-files', '-z', '--', 'bench.py', 'benchcore', 'cases', 'fixtures', 'hidden'], cwd=ROOT)
    for entry in filter(None, listing.split(b'\0')):
        relative = Path(os.fsdecode(entry))
        source = ROOT / relative
        if not source.resolve().is_relative_to(ROOT) or not stat.S_ISREG(source.lstat().st_mode):
            raise ValueError(f'Expected a regular tracked benchmark input: {relative}')
        destination = directory / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    (directory / 'results').mkdir()
    model = config['model']
    agent = config['agent']
    container_config = {
        'model': {**model, 'base_url': 'http://127.0.0.1:18731/v1', 'api_key': 'none'},
        'generation': config['generation'],
        'agent': {**agent, 'provider': 'llm-bench-local'},
        'judge': {'enabled': False},
    }
    save_json(directory / 'config.json', container_config)


def validate_artifacts(path):
    info = path.lstat()
    if stat.S_ISDIR(info.st_mode):
        for child in path.iterdir():
            validate_artifacts(child)
    elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError(f'Will not publish a symlink, hard link or special file: {path.name!r}')


def podman_command(image, name, project, outputs, relay_dir, args):
    return [
        'podman', 'run', '--rm', '--pull=never', '--name', name, '--init',
        '--userns=keep-id:uid=0,gid=0', '--user=0:0', '--network=none', '--http-proxy=false',
        '--read-only', '--cap-drop=all', '--security-opt=no-new-privileges',
        '--pids-limit=256', '--memory=4g',
        '-v', f'{project}:/bench:ro,Z', '-v', f'{outputs}:/bench/results:rw,Z',
        '-v', f'{relay_dir}:/relay:ro,Z', '--', image, *args,
    ]


def run_container(args):
    config = read_config()
    local_endpoint(config['model']['base_url'])
    if not config['agent']['enabled']:
        raise ValueError('Enable agent.enabled to use the isolated quality runner')
    config['model']['id'] = model_id(config)
    results = ROOT / 'results'
    results.mkdir(exist_ok=True)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')
    run_id = getattr(args, 'run_id', None) or f'isolated-{stamp}-{uuid.uuid4().hex[:6]}'
    if not safe_id(run_id):
        raise ValueError('Invalid run ID')
    target = results / run_id
    tool_target = results / 'tool-eval-bench' / run_id
    with_tool = getattr(args, 'with_tool_eval', False)
    if target.exists() or target.is_symlink() or (with_tool and (tool_target.exists() or tool_target.is_symlink())):
        raise FileExistsError(f'Run ID already exists: {run_id}')
    spec_path = getattr(args, 'repeat_spec', None)
    spec = validate_spec(load_json(spec_path)) if spec_path else None
    if spec and not matches_model(spec, config['model']['id']):
        raise ValueError('Repeat specification model_id does not match the configured model')
    if with_tool:
        subprocess.run([sys.executable, str(TOOL_BRIDGE), 'probe', '--check-tools'], check=True)
    if spec:
        assign(results, run_id, ('quality', 'tool') if with_tool else ('quality',), spec)

    container_args = ['check'] if args.action == 'check' else ['--suite', args.suite, '--run-id', run_id]
    if getattr(args, 'only', None):
        container_args += ['--only', args.only]

    with tempfile.TemporaryDirectory(prefix='llm-bench-relay-', dir='/tmp') as sock_dir, \
         tempfile.TemporaryDirectory(prefix='.isolated-', dir=results) as stage:
        project = Path(stage) / 'project'
        outputs = Path(stage) / 'outputs'
        outputs.mkdir()
        stage_project(project, config)
        name = f'llm-bench-quality-{uuid.uuid4().hex}'
        command = podman_command(args.image, name, project, outputs, Path(sock_dir), container_args)
        with model_relay(Path(sock_dir), config):
            try:
                completed = subprocess.run(command, check=False)
            finally:
                # Also handles a Ctrl-C before Podman's automatic removal finishes.
                subprocess.run(['podman', 'rm', '--force', '--ignore', name], check=True,
                               stdout=subprocess.DEVNULL)
        if args.action != 'check':
            artifact = outputs / run_id
            if artifact.exists() or artifact.is_symlink():
                validate_artifacts(artifact)
                if not artifact.is_dir() or not (artifact / 'manifest.json').is_file():
                    raise ValueError('Container output does not have the expected run layout')
                artifact.rename(target)
                print(f'Quality results: {target}', flush=True)
            elif completed.returncode == 0:
                raise RuntimeError('Quality container did not produce a run directory')
        if completed.returncode:
            return completed.returncode
    if with_tool:
        return subprocess.run([sys.executable, str(TOOL_BRIDGE), 'run', '--suite', 'standard',
                               '--run-id', run_id], check=False).returncode
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', default=IMAGE, help='Local benchmark image tag or image ID')
    actions = parser.add_subparsers(dest='action', required=True)
    actions.add_parser('build', help='Build/pull image dependencies (requires Internet)')
    actions.add_parser('check', help='Validate offline container, Pi and model relay without running cases')
    run = actions.add_parser('run', help='Run quality in the foreground; semantic scoring is always deferred')
    run.add_argument('--suite', choices=('smoke', 'standard'), default='standard')
    run.add_argument('--run-id')
    run.add_argument('--repeat-spec', type=Path, help='Record verified runtime specification JSON for repeat summaries')
    run.add_argument('--only', help='Comma-separated case IDs (validation only; not a full run)')
    run.add_argument('--with-tool-eval', action='store_true', help='After standard quality, run standard tool-eval on the host')
    args = parser.parse_args(argv)
    if getattr(args, 'with_tool_eval', False) and (args.suite != 'standard' or args.only):
        parser.error('--with-tool-eval requires an unfiltered standard quality run')
    try:
        rootless = subprocess.check_output(['podman', 'info', '--format', '{{.Host.Security.Rootless}}'], text=True)
        if os.geteuid() == 0 or rootless.strip() != 'true':
            raise RuntimeError('Run this command as an ordinary user with rootless Podman, not sudo')
        if args.action == 'build':
            return subprocess.run(['podman', 'build', f'--tag={args.image}', str(BUILD_CONTEXT)]).returncode
        return run_container(args)
    except KeyboardInterrupt:
        return 130
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
