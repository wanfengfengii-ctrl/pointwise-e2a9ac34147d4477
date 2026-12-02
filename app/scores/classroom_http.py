import argparse
import sqlite3
from contextlib import closing
from dataclasses import asdict
from functools import partial
from http.server import ThreadingHTTPServer

from app.grading.finish import finish
from app.grading.results import init_results
from app.intake.inbox import init_inbox, list_seat_reports, list_seat_strikes
from app.intake.receive import receive
from app.protocol import JsonHandler, NotFoundError, fields, label
from app.records.cases import init_cases
from app.records.lookup import lookup
from app.scores.assignment import find_assignment
from app.scores.catalog import get_score_version, init_catalog, save_score
from app.scores.rounds import get_round, init_rounds, start_round


def connect_classroom(database):
    db = sqlite3.connect(database, timeout=10, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    return db


def initialize_classroom(database):
    with closing(connect_classroom(database)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        init_catalog(db)
        init_rounds(db)
        init_inbox(db)
        init_results(db)
        init_cases(db)


def read_assignment(db, assignment_id):
    assignment = find_assignment(db, assignment_id)
    return {**asdict(assignment), 'score': get_score_version(db, assignment.version)}


def read_reports(db, round_id, seat):
    round_data = get_round(db, round_id)
    label(seat, 'seat')
    if seat not in {assignment['seat'] for assignment in round_data['assignments']}:
        raise NotFoundError('Unknown seat in this round')
    reports = list_seat_reports(db, round_id, seat)
    return {'reports': reports, 'strikes': list_seat_strikes(reports)}


_WRITE_ROUTES = {
    '/save_score': (save_score, ('name', 'beats', 'exercises')),
    '/start_round': (start_round, ('version', 'class_id', 'seats')),
    '/finish': (finish, ('request_id', 'round_id', 'exercise_id')),
}
_READ_ROUTES = {
    '/score_version': (get_score_version, ('version',)),
    '/round': (get_round, ('round_id',)),
    '/assignment': (read_assignment, ('assignment_id',)),
    '/reports': (read_reports, ('round_id', 'seat')),
}


class ClassroomHandler(JsonHandler):
    def __init__(self, *args, database):
        self.database = database
        super().__init__(*args)

    def dispatch(self, path, data):
        with closing(connect_classroom(self.database)) as db:
            if path == '/receive':
                return receive(db, data)
            if path in _WRITE_ROUTES:
                action, arguments = _WRITE_ROUTES[path]
                return action(db, **fields(data, *arguments))
            with db:
                db.execute('BEGIN')
                if path == '/lookup':
                    return lookup(db, data)
                if path in _READ_ROUTES:
                    action, arguments = _READ_ROUTES[path]
                    return action(db, **fields(data, *arguments))
                raise NotFoundError('Unknown classroom route')


def serve_classroom(database, port=8000):
    initialize_classroom(database)
    handler = partial(ClassroomHandler, database=database)
    return ThreadingHTTPServer(('127.0.0.1', port), handler)


def main():
    parser = argparse.ArgumentParser(description='Run the percussion classroom service')
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', type=int, default=8000)
    options = parser.parse_args()
    with serve_classroom(options.db, options.port) as server:
        print(f'Classroom listening on http://127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == '__main__':
    main()
