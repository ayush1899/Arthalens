"""Install the pinned Apache-2.0 FLAME2 Hindi classifier for offline inference."""

import hashlib
import os
from pathlib import Path
from urllib.request import urlopen

REV = "978e04066859da8b9be884d634acf3bfc361a1da"
SHA = "1492f4cc304b86fec063db9d40b674b86acf8e262b9e9ed7c186c3f2440b1492"
ROOT = Path(__file__).resolve().parents[1] / "data" / "models" / "flame2-hindi"


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    for name in ("README.md", "config.json", "tokenizer_config.json", "tokenizer.json", "model.safetensors"):
        target = ROOT / name
        tmp = target.with_suffix(".part")
        url = f"https://huggingface.co/Kenpache/flame2-hindi/resolve/{REV}/{name}"
        digest = hashlib.sha256()
        with urlopen(url, timeout=120) as response, tmp.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                digest.update(chunk)
                output.write(chunk)
        if name == "model.safetensors" and digest.hexdigest() != SHA:
            raise ValueError("Weight digest mismatch")
        os.replace(tmp, target)
        print(name, target.stat().st_size, flush=True)


if __name__ == "__main__":
    main()
