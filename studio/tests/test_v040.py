import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app import STUDIO_VERSION
from launch import compatible


def test_launcher():
    assert compatible({"studio":STUDIO_VERSION,"schema_version":3})
    assert not compatible({})
    with pytest.raises(SystemExit,match="Ctrl"):
        compatible({"studio":"0.3.0"})


def test_filter_and_downloads(tmp_path):
    client=TestClient(create_app(tmp_path),base_url="http://127.0.0.1:8765")
    page=client.get("/acquire?grade=6&subject=Science&medium=English&curriculum=CBSE")
    assert page.status_code==200 and 'method="get" action="/acquire"' in page.text
    assert compatible(client.get("/health").json())
    assert client.get("/download-jobs").json()==[]
