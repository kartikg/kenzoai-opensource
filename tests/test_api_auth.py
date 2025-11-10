import importlib
import os

import pytest

os.environ["KENZO_API_KEY"] = "test-secret"  # ensure app loads with API key
app = importlib.reload(importlib.import_module("app"))


@pytest.mark.asyncio
async def test_require_api_key_accepts_valid_header():
    app.API_KEY = "test-secret"
    await app.require_api_key(x_kenzo_api_key="test-secret")


@pytest.mark.asyncio
async def test_require_api_key_rejects_missing_header():
    app.API_KEY = "test-secret"
    with pytest.raises(app.HTTPException) as exc:
        await app.require_api_key()
    assert exc.value.status_code == 401
