"""Download local Apache-2.0 Kokoro ONNX TTS weights into data/models/."""

from __future__ import annotations

import httpx

from backend.core.config import MODELS_DIR

FILES = {
    "kokoro-v1.0.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
    "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
}


def main() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    with httpx.Client(follow_redirects=True, timeout=180.0) as client:
        for fname, url in FILES.items():
            dest = MODELS_DIR / fname
            if dest.exists() and dest.stat().st_size > 1_000_000:
                print(f"Already present: {dest} ({dest.stat().st_size} bytes)")
                continue
            print(f"Downloading {fname}...")
            tmp = dest.with_suffix(".part")
            with client.stream("GET", url) as resp:
                resp.raise_for_status()
                with tmp.open("wb") as fh:
                    for ch in resp.iter_bytes(chunk_size=131072):
                        fh.write(ch)
            tmp.replace(dest)
            print(f"Saved: {dest} ({dest.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
