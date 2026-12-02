from app.records.cases import list_class_cases


def build_review_book(db, class_id):
    return {'class_id': class_id, 'cases': list_class_cases(db, class_id)}
