"""Unit tests for LocalStorage and S3Storage backends."""

from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError

from app.storage.local import LocalStorage
from app.storage.s3 import S3Storage


@pytest.mark.asyncio
async def test_local_storage_crud_and_traversal_guard(tmp_path: Path) -> None:
    store = LocalStorage(tmp_path / "uploads")
    await store.put("jobs/j1/original.jpg", b"hello")
    assert await store.exists("jobs/j1/original.jpg")
    assert await store.get("jobs/j1/original.jpg") == b"hello"

    await store.delete_prefix("jobs/j1/")
    assert not await store.exists("jobs/j1/original.jpg")

    with pytest.raises(ValueError):
        await store.get("../../outside.txt")


@pytest.mark.asyncio
async def test_s3_storage_crud_and_bucket_creation() -> None:
    mock_client = MagicMock()
    not_found_err = ClientError({"Error": {"Code": "404"}}, "HeadBucket")
    mock_client.head_bucket.side_effect = not_found_err
    mock_client.get_object.return_value = {"Body": BytesIO(b"pdf-bytes")}

    paginator = MagicMock()
    paginator.paginate.return_value = [{"Contents": [{"Key": "jobs/j1/original.pdf"}]}]
    mock_client.get_paginator.return_value = paginator

    with patch("app.storage.s3.boto3.client", return_value=mock_client):
        store = S3Storage(
            endpoint_url="http://localhost:9000",
            bucket="rx-digitizer",
            access_key="minioadmin",
            secret_key="minioadmin",
        )
        await store.put("jobs/j1/original.pdf", b"pdf-bytes", content_type="application/pdf")
        mock_client.create_bucket.assert_called_once_with(Bucket="rx-digitizer")
        mock_client.put_object.assert_called_once()

        data = await store.get("jobs/j1/original.pdf")
        assert data == b"pdf-bytes"

        assert await store.exists("jobs/j1/original.pdf") is True

        await store.delete_prefix("jobs/j1/")
        mock_client.delete_objects.assert_called_once()
