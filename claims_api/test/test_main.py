import sys
import os

from fastapi.testclient import TestClient
from unittest.mock import patch

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from main import app


client = TestClient(app)

def test_index():
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]

def test_claim_missing_package():
    response = client.get("/claim")
    assert response.status_code == 422

def test_claim_fake_package():
    response = client.get("/claim", params={"requested_package": "randomfakepackagethatdoesntexistplzzz==0.0.1"})
    assert "Version not found" in response.text

def test_rapports():
    with patch("utils.generate_html.os.listdir") as mock_listdir:
        mock_listdir.return_value = ["rapport1.txt", "rapport2.txt"]
        response = client.get("/rapports")
        assert response.status_code == 200
        assert "rapport1.txt" in response.text
        assert "rapport2.txt" in response.text
