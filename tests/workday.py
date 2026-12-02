import json
import tempfile
from contextlib import ExitStack
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app.scores.classroom_http import serve_classroom
from app.station.local_http import serve_station


def load_sample():
    path = Path(__file__).resolve().parents[1] / 'samples' / 'workday.json'
    return json.loads(path.read_text(encoding='utf-8'))


class HttpFailure(Exception):
    def __init__(self, status, body):
        super().__init__(f'HTTP {status}: {body}')
        self.status = status
        self.body = body


class Endpoint:
    def __init__(self, factory):
        self.factory = factory
        self.server = None
        self.thread = None
        self.port = 0

    @property
    def url(self):
        return f'http://127.0.0.1:{self.port}'

    def start(self):
        if self.server is not None:
            raise RuntimeError('Endpoint is already running')
        self.server = self.factory(self.port)
        self.port = self.server.server_port
        self.thread = Thread(
            target=self.server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True,
        )
        self.thread.start()
        return self

    def stop(self):
        if self.server is None:
            return
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()
        self.server = None
        self.thread = None

    def restart(self):
        self.stop()
        self.start()

    def post(self, path, data):
        request = Request(self.url + path, data=json.dumps(data).encode('utf-8'),
                          headers={'Content-Type': 'application/json'}, method='POST')
        try:
            with urlopen(request, timeout=10) as response:
                return json.load(response)
        except HTTPError as error:
            with error:
                raise HttpFailure(error.code, json.load(error)) from error


class ClassroomDay:
    def __enter__(self):
        self.resources = ExitStack()
        try:
            directory = Path(self.resources.enter_context(tempfile.TemporaryDirectory(
                prefix='percussion-classroom-',
            )))
            self.sample = load_sample()
            self.center = self.add_endpoint(lambda port: serve_classroom(
                directory / 'classroom.sqlite3', port,
            ))
            self.stations = {}
            for seat in self.sample['seats']:
                self.stations[seat] = self.add_endpoint(
                    lambda port, seat=seat: serve_station(
                        directory / f'{seat}.sqlite3', seat, self.center.url, port,
                    ),
                )
            self.round_data = None
            return self
        except BaseException:
            self.resources.close()
            raise

    def __exit__(self, *exc):
        self.resources.close()

    def add_endpoint(self, factory):
        endpoint = Endpoint(factory)
        self.resources.callback(endpoint.stop)
        return endpoint.start()

    def save(self, score=None):
        return self.center.post('/save_score', self.sample['score'] if score is None else score)

    def start_round(self, version, seats=None):
        return self.center.post('/start_round', {
            'version': version, 'class_id': self.sample['class_id'],
            'seats': self.sample['seats'] if seats is None else seats,
        })

    def prepare(self):
        self.round_data = self.start_round(self.save()['version'])
        for seat in self.stations:
            self.open(seat)
        return self.round_data

    def assignment(self, seat, round_data=None):
        current = self.round_data if round_data is None else round_data
        return next(assignment for assignment in current['assignments'] if assignment['seat'] == seat)

    def open(self, seat, assignment=None):
        assignment = self.assignment(seat) if assignment is None else assignment
        return self.stations[seat].post('/open_station', {
            key: assignment[key] for key in ('round_id', 'assignment_id', 'station_id')
        })

    def act(self, seat, kind, beat, action_id, round_data=None):
        return self.stations[seat].post('/act', {
            'station_id': self.assignment(seat, round_data)['station_id'],
            'action_id': action_id, 'kind': kind, 'beat': beat,
        })['report']

    def hit(self, seat, beat, action_id):
        self.act(seat, 'advance', beat, f'move-{action_id}')
        return self.act(seat, 'strike', beat, action_id)

    def collect(self, seat, first=4, last=6):
        return self.stations[seat].post('/collect', {
            'station_id': self.assignment(seat)['station_id'], 'first': first, 'last': last,
        })['report']

    def deliver(self, report):
        return self.center.post('/receive', report)

    def reports(self, seat, round_data=None):
        current = self.round_data if round_data is None else round_data
        return self.center.post('/reports', {'round_id': current['round_id'], 'seat': seat})

    def close_duet(self):
        return {seat: self.act(seat, 'advance', 7, 'close-duet') for seat in self.stations}

    def deliver_duet(self):
        return {seat: self.deliver(self.collect(seat)) for seat in self.stations}

    def finish(self, request_id, exercise_id='duet', round_data=None):
        current = self.round_data if round_data is None else round_data
        return self.center.post('/finish', {
            'request_id': request_id, 'round_id': current['round_id'], 'exercise_id': exercise_id,
        })

    def lookup(self, request_id):
        return self.center.post('/lookup', {'request_id': request_id})

    def book(self):
        return self.center.post('/lookup', {'class_id': self.sample['class_id']})
