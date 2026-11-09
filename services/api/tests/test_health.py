import asyncio
from unittest.mock import MagicMock

import httpx
import psycopg
import pytest

from abc_api.main import app


@pytest.mark.parametrize("path", ["/health", "/api/v1/health"])
def test_database_failure_and_recovery(monkeypatch, path):
    connection = MagicMock()
    connection.__enter__.return_value.execute.return_value.fetchone.return_value = (1,)
    connect = MagicMock(
        side_effect=[psycopg.OperationalError("private details"), connection]
    )
    monkeypatch.setattr(psycopg, "connect", connect)

    async def probe_twice():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://api.test"
        ) as client:
            return await client.get(path), await client.get(path)

    failed, recovered = asyncio.run(probe_twice())
    assert failed.status_code == 503
    assert failed.json() == {"status": "unavailable", "database": "down"}
    assert recovered.status_code == 200
    assert recovered.json() == {"status": "ok", "database": "up"}
    assert recovered.headers["cache-control"] == "no-store"
    connection.__enter__.return_value.execute.assert_called_once_with("SELECT 1")
