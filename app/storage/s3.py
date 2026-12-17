"""S3-compatible object storage backend (MinIO, SeaweedFS, Garage, RustFS)."""

import asyncio
from typing import Any

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError


class S3Storage:
    """Store job artifacts in an S3-compatible object store."""

    def __init__(
        self,
        endpoint_url: str,
        bucket: str,
        access_key: str,
        secret_key: str,
    ) -> None:
        if not bucket:
            raise ValueError("S3_BUCKET must be configured for S3 storage backend")
        self.bucket = bucket
        self._bucket_checked = False
        self._client: Any = boto3.client(
            "s3",
            endpoint_url=endpoint_url or None,
            aws_access_key_id=access_key or None,
            aws_secret_access_key=secret_key or None,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

    def _ensure_bucket_sync(self) -> None:
        if self._bucket_checked:
            return
        try:
            self._client.head_bucket(Bucket=self.bucket)
        except ClientError as exc:
            error_code = str(exc.response.get("Error", {}).get("Code", ""))
            if error_code in ("404", "NoSuchBucket", "NotFound"):
                self._client.create_bucket(Bucket=self.bucket)
            else:
                raise
        self._bucket_checked = True

    async def put(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> None:
        clean_key = key.lstrip("/")

        def _upload() -> None:
            self._ensure_bucket_sync()
            self._client.put_object(
                Bucket=self.bucket,
                Key=clean_key,
                Body=data,
                ContentType=content_type,
            )

        await asyncio.to_thread(_upload)

    async def get(self, key: str) -> bytes:
        clean_key = key.lstrip("/")

        def _download() -> bytes:
            try:
                resp = self._client.get_object(Bucket=self.bucket, Key=clean_key)
                return resp["Body"].read()
            except ClientError as exc:
                code = str(exc.response.get("Error", {}).get("Code", ""))
                if code in ("NoSuchKey", "404", "NotFound"):
                    raise FileNotFoundError(key) from exc
                raise

        return await asyncio.to_thread(_download)

    async def delete(self, key: str) -> None:
        clean_key = key.lstrip("/")

        def _delete() -> None:
            self._client.delete_object(Bucket=self.bucket, Key=clean_key)

        await asyncio.to_thread(_delete)

    async def delete_prefix(self, prefix: str) -> None:
        clean_prefix = prefix.lstrip("/")

        def _delete_all() -> None:
            paginator = self._client.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=self.bucket, Prefix=clean_prefix):
                objects = [{"Key": obj["Key"]} for obj in page.get("Contents", [])]
                if objects:
                    self._client.delete_objects(
                        Bucket=self.bucket,
                        Delete={"Objects": objects, "Quiet": True},
                    )

        await asyncio.to_thread(_delete_all)

    async def exists(self, key: str) -> bool:
        clean_key = key.lstrip("/")

        def _head() -> bool:
            try:
                self._client.head_object(Bucket=self.bucket, Key=clean_key)
                return True
            except ClientError:
                return False

        return await asyncio.to_thread(_head)
