import json
from http.server import BaseHTTPRequestHandler


MAX_INTEGER = (1 << 63) - 1


class RequestError(ValueError):
    status = 400
    code = 'invalid_request'


class NotFoundError(RequestError):
    status = 404
    code = 'not_found'


class ConflictError(RequestError):
    status = 409
    code = 'conflict'


class NotReadyError(ConflictError):
    code = 'not_ready'


class UnavailableError(RequestError):
    status = 503
    code = 'unavailable'


def fields(value, *required):
    if not isinstance(value, dict) or set(value) != set(required):
        raise RequestError('Expected JSON fields: ' + ', '.join(required))
    return value


def label(value, name):
    if not isinstance(value, str) or not value.strip():
        raise RequestError(f'{name} must be nonempty text')
    try:
        value.encode('utf-8')
    except UnicodeEncodeError as error:
        raise RequestError(f'{name} must be valid UTF-8 text') from error
    return value


def positive_integer(value, name, upper=MAX_INTEGER):
    if type(value) is not int or not 1 <= value <= upper:
        raise RequestError(f'{name} must be an integer from 1 to {upper}')
    return value


class JsonHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # The response carries the request outcome for local callers.
        return

    def read_object(self):
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length <= 0:
                raise ValueError('empty body')
            value = json.loads(self.rfile.read(length).decode('utf-8'))
        except (ValueError, RecursionError) as error:
            raise RequestError('Expected a UTF-8 JSON request body') from error
        if not isinstance(value, dict):
            raise RequestError('Expected a JSON object')
        return value

    def write_json(self, status, value):
        body = json.dumps(value, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        try:
            response = self.dispatch(self.path, self.read_object())
        except RequestError as error:
            self.write_json(error.status, {'error': error.code, 'message': str(error)})
        else:
            self.write_json(200, response)
