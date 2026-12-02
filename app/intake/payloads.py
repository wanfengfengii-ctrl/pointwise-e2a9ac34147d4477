import json
from dataclasses import dataclass

from app.protocol import RequestError, fields, label, positive_integer


_ORIGIN_FIELDS = ('round_id', 'seat', 'assignment_id', 'station_id', 'report_id', 'kind')


@dataclass(frozen=True)
class ReportPayload:
    round_id: int
    seat: str
    assignment_id: str
    station_id: str
    report_id: str
    kind: str
    content: dict

    def wire(self):
        return {**{key: getattr(self, key) for key in _ORIGIN_FIELDS}, **self.content}


def parse_strike(data):
    fields(data, 'strike_id', 'beat', 'ordinal')
    return {
        'strike_id': label(data['strike_id'], 'strike_id'),
        'beat': positive_integer(data['beat'], 'beat'),
        'ordinal': positive_integer(data['ordinal'], 'ordinal'),
    }


def parse_window(data):
    first = positive_integer(data['first'], 'first')
    last = positive_integer(data['last'], 'last')
    if first > last or not isinstance(data['strikes'], list):
        raise RequestError('A window report requires an ordered range and a strikes list')
    strikes = []
    seen = set()
    prior_ordinal = 0
    prior_beat = first
    for item in data['strikes']:
        strike = parse_strike(item)
        if not prior_beat <= strike['beat'] <= last:
            raise RequestError('Window strikes must be inside the range in playing order')
        if strike['ordinal'] <= prior_ordinal or strike['strike_id'] in seen:
            raise RequestError('Window strikes must have distinct identities in original order')
        seen.add(strike['strike_id'])
        prior_beat, prior_ordinal = strike['beat'], strike['ordinal']
        strikes.append(strike)
    return {'first': first, 'last': last, 'strikes': strikes}


def parse_report(data):
    if not isinstance(data, dict):
        raise RequestError('Expected a report object')
    kind = data.get('kind')
    if kind == 'window':
        fields(data, *_ORIGIN_FIELDS, 'first', 'last', 'strikes')
        content = parse_window(data)
    elif kind == 'strike':
        fields(data, *_ORIGIN_FIELDS, 'strike')
        content = {'strike': parse_strike(data['strike'])}
    elif kind == 'progress':
        fields(data, *_ORIGIN_FIELDS, 'beat')
        content = {'beat': positive_integer(data['beat'], 'beat')}
    else:
        raise RequestError('Unknown report kind')
    return ReportPayload(
        round_id=positive_integer(data['round_id'], 'round_id'),
        seat=label(data['seat'], 'seat'),
        assignment_id=label(data['assignment_id'], 'assignment_id'),
        station_id=label(data['station_id'], 'station_id'),
        report_id=label(data['report_id'], 'report_id'),
        kind=kind,
        content=content,
    )


def canonical_payload(report):
    return json.dumps(report, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def report_strikes(report):
    if report['kind'] == 'window':
        return report['strikes']
    if report['kind'] == 'strike':
        return (report['strike'],)
    return ()
