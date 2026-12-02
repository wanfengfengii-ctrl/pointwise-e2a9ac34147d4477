from app.grading.results import get_result
from app.protocol import NotFoundError, RequestError, label
from app.records.book import build_review_book
from app.records.cases import get_case
from app.scores.rounds import class_has_round


def lookup(db, request):
    if set(request) == {'request_id'}:
        request_id = label(request['request_id'], 'request_id')
        case = get_case(db, request_id)
        if case is not None:
            return case
        result = get_result(db, request_id)
        if result is None:
            raise NotFoundError('Unknown finish request')
        if result.signed is not None:
            raise RuntimeError('A signed result must have an archive entry')
        return result.response()
    if set(request) == {'class_id'}:
        class_id = label(request['class_id'], 'class_id')
        if not class_has_round(db, class_id):
            raise NotFoundError('Unknown class')
        return build_review_book(db, class_id)
    raise RequestError('Provide exactly one of request_id and class_id')
