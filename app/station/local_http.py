import argparse
import json
from contextlib import closing
from functools import partial
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.protocol import JsonHandler, NotFoundError, UnavailableError, fields, label
from app.station.reports import collect
from app.station.session import act, open_station
from app.station.shared import init_shared_store, prepare_shared, shared_window
from app.station.store import connect_station, init_station_store


def fetch_assignment(classroom, assignment_id):
    request = Request(
        classroom.rstrip('/') + '/assignment',
        data=json.dumps({'assignment_id': assignment_id}).encode('utf-8'),
        headers={'Content-Type': 'application/json'},
        method='POST',
    )
    try:
        with urlopen(request, timeout=5) as response:
            return json.load(response)
    except HTTPError as error:
        error.close()
        if error.code == 404:
            raise NotFoundError('Unknown station assignment') from error
        raise UnavailableError('Classroom could not provide the assignment') from error
    except (URLError, TimeoutError) as error:
        raise UnavailableError('Classroom is unavailable for first-time opening') from error


class StationHandler(JsonHandler):
    def __init__(self, *args, database, seat, classroom):
        self.database = database
        self.seat = seat
        self.resolve_assignment = partial(fetch_assignment, classroom)
        super().__init__(*args)

    def dispatch(self, path, data):
        with closing(connect_station(self.database)) as db:
            if path == '/open_station':
                fields(data, 'round_id', 'assignment_id', 'station_id')
                return open_station(db, self.seat, self.resolve_assignment, **data)
            if path == '/act':
                fields(data, 'station_id', 'action_id', 'kind', 'beat')
                return act(db, **data)
            if path == '/collect':
                fields(data, 'station_id', 'first', 'last')
                return {'report': collect(db, **data)}
            if path == '/shared_window':
                fields(data, 'station_id', 'exercise_id')
                return shared_window(db, **data)
            if path == '/prepare_shared':
                fields(data, 'station_id', 'exercise_id', 'peer_material')
                return prepare_shared(db, **data)
            raise NotFoundError('Unknown station route')


def serve_station(database, seat, classroom, port=8001):
    label(seat, 'seat')
    init_station_store(database)
    with closing(connect_station(database)) as db, db:
        init_shared_store(db)
    handler = partial(StationHandler, database=database, seat=seat, classroom=classroom)
    return ThreadingHTTPServer(('127.0.0.1', port), handler)


def main():
    parser = argparse.ArgumentParser(description='Run one percussion station')
    parser.add_argument('--db', required=True)
    parser.add_argument('--seat', required=True)
    parser.add_argument('--classroom', required=True)
    parser.add_argument('--port', type=int, default=8001)
    options = parser.parse_args()
    with serve_station(options.db, options.seat, options.classroom, options.port) as server:
        print(f'{options.seat} listening on http://127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == '__main__':
    main()
