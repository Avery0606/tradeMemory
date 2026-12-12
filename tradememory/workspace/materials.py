"""Immutable original files and their lightweight display metadata."""

import base64
import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from PIL import Image, ImageOps

from ..models.context import estimate


def decode_text(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("gb18030")


class MaterialStore:
    def __init__(self, directory: Path):
        self.directory = directory

    def import_file(self, name: str, encoded: str) -> dict:
        name = Path(name).name
        suffix = Path(name).suffix.lower()
        if suffix not in (".png", ".jpg", ".jpeg", ".txt", ".md"):
            raise ValueError("仅支持 PNG、JPG、TXT 和 MD 文件")
        data = base64.b64decode(encoded, validate=True)
        material_id = str(uuid4())
        original = "original" + suffix
        info = {"id": material_id, "name": name, "path": f"materials/{material_id}/{original}"}
        with TemporaryDirectory(dir=self.directory) as staging:
            folder = Path(staging) / material_id
            folder.mkdir()
            (folder / original).write_bytes(data)
            if suffix in (".png", ".jpg", ".jpeg"):
                try:
                    with Image.open(BytesIO(data)) as image:
                        if image.format != ("PNG" if suffix == ".png" else "JPEG"):
                            raise ValueError("图片格式与扩展名不符")
                        thumb = ImageOps.exif_transpose(image)
                        thumb.thumbnail((320, 200))
                        thumb.convert("RGBA").save(folder / "thumb.png")
                except (OSError, Image.DecompressionBombError) as error:
                    raise ValueError("图片损坏或无法解码") from error
                info.update(kind="image", estimated=1024, mime="image/png" if suffix == ".png" else "image/jpeg")
            else:
                try:
                    text = decode_text(data)
                except UnicodeError as error:
                    raise ValueError("无法识别文本编码") from error
                # The sample reference points at the last nonblank line of the original.
                lines = text.splitlines()
                line = next((i for i in range(len(lines), 0, -1) if lines[i - 1].strip()), 1)
                info.update(kind="text", estimated=estimate(text), line=line, excerpt=lines[line - 1].strip()[:80] if lines else "")
            (folder / "info.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
            folder.rename(self.directory / material_id)
        return info

    def describe(self, material_id: str) -> dict:
        folder = self.directory / str(UUID(material_id))
        info = json.loads((folder / "info.json").read_text(encoding="utf-8"))
        if not (folder / Path(info["path"]).name).is_file():
            raise FileNotFoundError(f"{info['name']} 的原件不存在")
        return info

    def read(self, material_id: str, thumbnail: bool) -> str:
        info = self.describe(material_id)
        folder = self.directory / info["id"]
        path = folder / Path(info["path"]).name
        if info["kind"] == "text":
            return decode_text(path.read_bytes())
        if thumbnail:
            path = folder / "thumb.png"
        mime = "image/png" if thumbnail else info["mime"]
        return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")
