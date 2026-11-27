"""Read damaged legacy JSON without rewriting or hiding its original bytes."""

import json
from sqlalchemy import JSON
from sqlalchemy.types import TypeDecorator


class LegacyJSON(TypeDecorator):
    impl = JSON
    cache_ok = True

    def result_processor(self, dialect, coltype):
        return lambda value: self.process_result_value(value, dialect)

    def bind_processor(self, dialect):
        return lambda value: self.process_bind_param(value, dialect)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        try:
            return json.loads(value)
        except (ValueError, TypeError):
            return value  # Preserve malformed input; serializers mark it unknown.

    def process_bind_param(self, value, dialect):
        if isinstance(value, str):
            return value
        return json.dumps(value) if value is not None else None
