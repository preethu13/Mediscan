"""Local filesystem storage implementation with path traversal protection."""

import asyncio
import shutil
from pathlib import Path


class LocalStorage:
    """Store job artifacts on local disk under a fixed root directory."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir.resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        clean_key = key.lstrip("/").replace("\\", "/")
        candidate = (self.base_dir / clean_key).resolve()
        if not candidate.is_relative_to(self.base_dir):
            raise ValueError(f"Invalid storage key outside root: {key}")
        return candidate

    async def put(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> None:
        del content_type
        target = self._resolve(key)

        def _write() -> None:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)

        await asyncio.to_thread(_write)

    async def get(self, key: str) -> bytes:
        target = self._resolve(key)

        def _read() -> bytes:
            if not target.is_file():
                raise FileNotFoundError(key)
            return target.read_bytes()

        return await asyncio.to_thread(_read)

    async def delete(self, key: str) -> None:
        target = self._resolve(key)

        def _unlink() -> None:
            if target.is_file():
                target.unlink()

        await asyncio.to_thread(_unlink)

    async def delete_prefix(self, prefix: str) -> None:
        clean_prefix = prefix.strip("/").replace("\\", "/")
        if not clean_prefix:
            return
        target = self._resolve(clean_prefix)

        def _rm() -> None:
            if target.is_dir():
                shutil.rmtree(target, ignore_errors=True)
            elif target.is_file():
                target.unlink()
            else:
                parent = target.parent
                if parent.is_dir():
                    for item in parent.glob(f"{target.name}*"):
                        if item.is_dir():
                            shutil.rmtree(item, ignore_errors=True)
                        elif item.is_file():
                            item.unlink()

        await asyncio.to_thread(_rm)

    async def exists(self, key: str) -> bool:
        target = self._resolve(key)
        return await asyncio.to_thread(target.is_file)
