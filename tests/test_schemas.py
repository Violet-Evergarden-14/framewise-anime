import json
from pathlib import Path

from sakuga.schemas import SCHEMA_MODELS, schemas_as_text

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS_DIR = ROOT / "schemas"


def test_schema_files_up_to_date():
    expected = schemas_as_text()
    on_disk = {p.name.replace(".schema.json", ""): p for p in SCHEMAS_DIR.glob("*.schema.json")}
    assert set(on_disk) == set(expected), (
        "schemas/ is out of date — run `python scripts/export_schemas.py`"
    )
    for name, text in expected.items():
        actual = on_disk[name].read_text(encoding="utf-8")
        assert actual == text, f"schema {name} differs from models; re-export schemas"


def test_schemas_are_valid_json_schema_objects():
    for name, model in SCHEMA_MODELS.items():
        schema = json.loads((SCHEMAS_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))
        assert schema["type"] == "object"
        assert "properties" in schema
        assert schema["title"] == model.__name__
