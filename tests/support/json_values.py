"""The values of a JSON document read by the tests, narrowed to the shape the test expects: a value of another shape
fails the test where it is read (ADR nessun-any-nei-test-e-negli-script)."""

from typing import cast


def json_object(value: object) -> dict[str, object]:
    assert isinstance(value, dict), f"atteso un oggetto JSON, trovato {value!r}"
    return cast(dict[str, object], value)


def json_array(value: object) -> list[object]:
    assert isinstance(value, list), f"atteso un array JSON, trovato {value!r}"
    return cast(list[object], value)


def json_objects(value: object) -> list[dict[str, object]]:
    return [json_object(item) for item in json_array(value)]


def json_text(value: object) -> str:
    assert isinstance(value, str), f"atteso un testo JSON, trovato {value!r}"
    return value


def json_at(document: object, *path: str | int) -> object:
    """The value at the path of keys and positions inside the document."""
    value = document
    for step in path:
        value = json_array(value)[step] if isinstance(step, int) else json_object(value)[step]
    return value


def json_optional_text(value: object) -> str | None:
    return None if value is None else json_text(value)
