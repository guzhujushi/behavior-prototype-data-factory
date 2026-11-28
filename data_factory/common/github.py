"""Authenticated, read-only GitHub API transport. Credentials stay inside gh."""
from dataclasses import dataclass
import json
import re
import subprocess
import time
from urllib.parse import urlencode


@dataclass
class Response:
    status_code: int
    headers: dict
    body: str

    def json(self):
        return json.loads(self.body)


class GitHubAPI:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def get(self, url, params=None, headers=None):
        prefix = 'https://api.github.com'
        if not url.startswith(prefix + '/'):
            raise ValueError('only official GitHub API allowed')
        path = url[len(prefix):]
        if not re.fullmatch(r'/[A-Za-z0-9_./%+-]+', path) or '..' in path:
            raise ValueError('invalid API path')
        # Before EVERY search, including searches across separate discovery calls.
        if path.startswith('/search/'):
            time.sleep(2)
        endpoint = path + ('?' + urlencode(params) if params else '')
        result = subprocess.run(
            ['gh', 'api', '--hostname', 'github.com', '--method', 'GET', '--include',
             '-H', 'Accept: application/vnd.github+json', endpoint],
            capture_output=True, text=True, timeout=60, check=False)
        output = result.stdout.replace('\r\n', '\n')
        head, separator, body = output.partition('\n\n')
        match = re.match(r'HTTP/\S+\s+(\d{3})', head)
        if not separator or not match:
            # Never echo gh stderr: auth/configuration failures may contain secrets.
            raise ValueError('gh api failed; check authenticated CLI configuration')
        response_headers = {}
        for line in head.splitlines()[1:]:
            key, colon, value = line.partition(':')
            if colon:
                response_headers[key.strip().lower()] = value.strip()
        status = int(match[1])
        if result.returncode and status == 200:
            raise ValueError('gh api returned an inconsistent response')
        return Response(status, response_headers, body)


def rate_limit_delay(response, *, now=None):
    """Return reset delay only for identified quota errors; never retry generic 403."""
    if response.status_code not in (403, 429):
        return None
    try:
        message = response.json().get('message', '').lower()
    except (ValueError, AttributeError):
        message = ''
    headers = response.headers
    if headers.get('x-ratelimit-remaining') != '0' and 'rate limit' not in message:
        return None
    now = time.time() if now is None else now
    try:
        reset = float(headers['x-ratelimit-reset'])
    except (KeyError, ValueError):
        # A secondary limit may supply Retry-After instead of a reset timestamp.
        if 'retry-after' not in headers:
            raise ValueError('rate limited without reset time; stopping safely') from None
        return max(2, float(headers['retry-after']))
    return max(2, reset - now + 1)


def wait_for_reset(seconds):
    """Sleep in bounded chunks so the supervising agent can report progress."""
    import sys
    deadline = time.monotonic() + seconds
    while (remaining := deadline - time.monotonic()) > 0:
        print(f'GitHub rate limit: waiting {remaining:.0f}s for reset', file=sys.stderr, flush=True)
        time.sleep(min(30, remaining))
