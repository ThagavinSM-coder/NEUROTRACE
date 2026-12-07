import os

from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from pathlib import Path

import json
import math
import threading
import auth
import pandas as pd
import numpy as np

from engine.core import train, generate, features, FEATURES
from engine.decision import decision


ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
DATA.mkdir(exist_ok=True)

RAW = [
    'account', 'timestamp', 'amount', 'hour',
    'device', 'location', 'recipient', 'is_fraud'
]

if not (DATA / 'transactions.csv').exists():
    generate(50000).to_csv(
        DATA / 'transactions.csv', index=False
    )

raw = pd.read_csv(
    DATA / 'transactions.csv',
    parse_dates=['timestamp']
)

print('Training AI models...', flush=True)

df, test, rf, metrics = train(raw=raw)

for name, frame in [
    ('train', df.iloc[:metrics['train']]),
    ('validation', df.iloc[
        metrics['train']:
        metrics['train'] + metrics['validation']
    ]),
    ('test', test)
]:
    frame = frame.copy()

    frame['decision'] = [
        decision(p, r[3:11])
        for p, r in zip(
            frame.previous_code, frame.reference
        )
    ]

    frame.to_csv(DATA / (name + '.csv'), index=False)

(DATA / 'evaluation.json').write_text(
    json.dumps(metrics, indent=2)
)

history = {
    k: v[RAW].copy()
    for k, v in df.groupby('account')
}

next_id = len(df)
last_time = df.timestamp.max()
lock = threading.Lock()

LIVE = DATA / 'live_transactions.csv'

public = [
    'reference', 'account', 'timestamp',
    'amount', 'previous_code', 'decision'
]


def records(frame):
    return json.loads(
        frame[public].to_json(
            orient='records',
            date_format='iso'
        )
    )


test['decision'] = [
    decision(p, r[3:11])
    for p, r in zip(test.previous_code, test.reference)
]

test_rows = records(test)
live_rows = []

if LIVE.exists() and LIVE.stat().st_size:

    saved = pd.read_csv(
        LIVE, parse_dates=['timestamp']
    )

    live_rows = records(saved)

    for k, v in saved.groupby('account'):
        history[k] = pd.concat(
            [history[k], v[RAW]],
            ignore_index=True
        )

    next_id += len(saved)
    last_time = max(last_time, saved.timestamp.max())


class Handler(BaseHTTPRequestHandler):

    def send(self, payload, kind, status=200, cookie=None):

        self.send_response(status)

        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')

        if cookie:
            self.send_header(
                'Set-Cookie',
                cookie + ('; Secure' if os.environ.get('RENDER') == 'true' else '')
            )

        self.end_headers()
        self.wfile.write(payload)


    def reply(self, obj, status=200):

        self.send(
            json.dumps(obj).encode(),
            'application/json',
            status
        )


    def do_GET(self):

        path = urlparse(self.path).path

        # Login and splash screen files

        if path in (
            '/', '/login.html', '/login.css',
            '/login.js', '/logo.svg'
        ):

            name = 'login.html' if path == '/' else path[1:]

            self.send(
                (ROOT / 'frontend' / name).read_bytes(),
                {
                    'login.html': 'text/html; charset=utf-8',
                    'login.css': 'text/css',
                    'login.js': 'text/javascript',
                    'logo.svg': 'image/svg+xml'
                }[name]
            )

        # Employee profile and session details

        elif path == '/api/session':

            employee = auth.get_employee(self.headers)

            self.reply({
                'authenticated': employee is not None,
                'employee': employee
            })

        # Protected dashboard files

        elif path in (
            '/dashboard', '/index.html',
            '/style.css', '/app.js', '/api/data'
        ):

            if not auth.authorized(self.headers):

                if path.startswith('/api/'):
                    self.reply({
                        'error': 'Authentication required'
                    }, 401)

                else:
                    self.send_response(303)
                    self.send_header('Location', '/')
                    self.end_headers()

                return

            if path == '/api/data':

                with lock:
                    self.reply(dict(
                        rows=test_rows,
                        live=live_rows,
                        total=len(df)
                    ))

            else:

                name = (
                    'index.html'
                    if path == '/dashboard'
                    else path[1:]
                )

                self.send(
                    (ROOT / 'frontend' / name).read_bytes(),
                    {
                        'index.html': 'text/html; charset=utf-8',
                        'style.css': 'text/css',
                        'app.js': 'text/javascript'
                    }[name]
                )

        elif path == '/favicon.ico':

            self.send(b'', 'image/x-icon', 204)

        else:

            self.send_error(404)


    def do_POST(self):

        global next_id, last_time

        path = urlparse(self.path).path

        # Origin validation

        if self.headers.get('Origin') not in (
            None,
            'http://127.0.0.1:8000',
            'http://localhost:8000',
            os.environ.get('RENDER_EXTERNAL_URL', '')
        ):

            self.reply({'error': 'Invalid origin'}, 403)
            return

        # Employee authentication

        if path == '/api/login':

            try:

                size = int(
                    self.headers.get('Content-Length', '0')
                )

                if not 0 < size <= 4096:
                    raise ValueError()

                d = json.loads(self.rfile.read(size))

                user = d['user']
                password = d['password']

                if (
                    not isinstance(user, str)
                    or not isinstance(password, str)
                    or len(password) > 256
                ):
                    raise ValueError()

                token, status = auth.login(
                    user,
                    password,
                    self.client_address[0]
                )

                if not token:

                    self.reply({
                        'error': (
                            'Too many attempts. Try again in five minutes.'
                            if status == 429
                            else 'Invalid employee ID or password'
                        )
                    }, status)

                    return

                auth.logout(self.headers)

                self.send(
                    b'{"ok":true}',
                    'application/json',
                    cookie=(
                        'nt_session=' + token +
                        '; HttpOnly; SameSite=Strict; '
                        'Path=/; Max-Age=1800'
                    )
                )

            except (ValueError, TypeError, KeyError):

                self.reply({
                    'error': 'Invalid login request'
                }, 400)

            return

        # Employee logout

        if path == '/api/logout':

            auth.logout(self.headers)

            self.send(
                b'{"ok":true}',
                'application/json',
                cookie=(
                    'nt_session=; HttpOnly; SameSite=Strict; '
                    'Path=/; Max-Age=0'
                )
            )

            return

        # Transaction prediction endpoint

        if path != '/api/predict':
            self.send_error(404)
            return

        if not auth.authorized(self.headers):

            self.reply({
                'error': 'Authentication required'
            }, 401)

            return

        try:

            size = int(
                self.headers.get('Content-Length', '0')
            )

            if not 0 < size <= 8192:
                raise ValueError('Invalid request size')

            d = json.loads(self.rfile.read(size))

            account = str(d['account']).strip().upper()
            amount = float(d['amount'])

            if account not in history:
                raise ValueError(
                    'Use an existing account ACC0000–ACC0799'
                )

            if not math.isfinite(amount) or not 0 < amount <= 1e9:
                raise ValueError('Invalid amount')

            vals = {}

            for k, m in [
                ('hour', 23),
                ('device', 7),
                ('location', 7),
                ('recipient', 29)
            ]:

                v = float(d[k])

                if not v.is_integer() or not 0 <= v <= m:
                    raise ValueError('Invalid ' + k)

                vals[k] = int(v)

            with lock:

                if next_id >= 36**4:
                    raise ValueError('Reference capacity reached')

                ts = (
                    last_time.normalize()
                    + pd.Timedelta(hours=vals['hour'])
                )

                if ts <= last_time:
                    ts += pd.Timedelta(days=1)

                row = pd.DataFrame([
                    dict(
                        account=account,
                        timestamp=ts,
                        amount=amount,
                        is_fraud=None,
                        **vals
                    )
                ])

                combined = pd.concat(
                    [history[account], row],
                    ignore_index=True
                )

                current = features(combined).tail(1).copy()

                current['reference'] = (
                    current.reference.str[:11]
                    + np.base_repr(next_id, 36).zfill(4)
                )

                scores = rf.live_predict(current)[:, 0]

                current['rulefit'], \
                current['xgboost'], \
                current['anomaly'] = scores

                current['score'] = float(
                    np.array(metrics['weights']) @ scores
                )

                current['decision'] = decision(
                    current.previous_code.iloc[0],
                    current.reference.iloc[0][3:11]
                )

                current['ai_rules'] = json.dumps(
                    rf.explain(current[FEATURES])
                )

                result = records(current)[0]

                if os.environ.get('RENDER') != 'true':
                    current.to_csv(
                        LIVE,
                        mode='a',
                        header=(
                            not LIVE.exists()
                            or LIVE.stat().st_size == 0
                        ),
                        index=False
                    )



                    history[account] = combined

                    next_id += 1
                    last_time = ts

                    live_rows.append(result)

            self.reply(result)

        except (
            ValueError, TypeError,
            KeyError, OverflowError
        ) as e:

            self.reply({'error': str(e)}, 400)



# Start NEUROTRACE server

if __name__ == '__main__':

    port = int(os.environ.get('PORT', '8000'))

    host = (
        '0.0.0.0'
        if os.environ.get('RENDER') == 'true'
        else '127.0.0.1'
    )

    print(
        f'NEUROTRACE running on {host}:{port}',
        flush=True
    )

    ThreadingHTTPServer(
        (host, port),
        Handler
    ).serve_forever()
