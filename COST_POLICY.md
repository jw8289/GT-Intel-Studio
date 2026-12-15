# Cost & Resource Policy — GT Intel Studio

## 1. Zero-Expenditure Default

GT Intel Studio operates on a **£0.00 additional expenditure** default policy. Every stage from source acquisition through 4K UHD master assembly executes locally using open-source software and verified manufacturer archives.

## 2. Authorised Interfaces & Paid Service Guardrails

- **Paid generative video services (e.g., Veo / Google Flow / Runway):** Disabled by default (`allow_paid_video_generation = false`). Never required to complete any documentary.
- **External LLM APIs (e.g., Gemini API):** Disabled unless an authorised API key is explicitly configured in the environment AND `max_api_spend_gbp > 0` or free-tier quota is explicitly verified. When unavailable, deterministic source-grounded synthesis executes locally at £0.00 cost.
- **TTS Narration:** Executed 100% locally via `kokoro-onnx` (Apache-2.0) with `espeak-ng` phonemiser fallback — £0.00 per minute.
- **Video Rendering:** Executed 100% locally via deterministic SVG/Canvas/HTML5/Three.js motion graphics + FFmpeg 6.x hardware-accelerated (`nvenc` / `qsv` / `vaapi` / `amf`) or `libx264`/`libx265` software encoding.

## 3. Configurable Resource Limits

Default guardrails defined in `configs/studio_limits.json` and enforced by `backend/core/limits.py`:

| Control | Default | Purpose |
|---|---:|---|
| `max_api_spend_gbp` | `0.00` | Hard ceiling on external API expenditure |
| `max_api_calls_per_job` | `0` | Prevents unapproved LLM/cloud calls |
| `max_generation_credits` | `0` | Blocks paid generative credit consumption |
| `max_concurrent_render_workers` | `auto` (CPU cores / 2, min 1) | Prevents OOM / thermal throttling |
| `max_disk_usage_gb` | `40.0` | Protects local storage from runaway caches |
| `max_production_retries` | `3` | Bounds automated QA defect correction loops |
| `max_render_duration_minutes` | `120` | Hard timeout on runaway render jobs |

## 4. Content-Hash Caching & Incremental Regeneration

- **Source & Asset Cache:** SHA-256 deduplication prevents re-downloading or re-extracting unchanged press packs.
- **Fact & Script Cache:** Document SHA-256 hash keys avoid re-running extraction on unchanged PDFs.
- **Sentence-Level Audio Cache:** Each narration sentence is keyed by `sha256(voice_id + speed + pronunciation_version + normalised_text)`. Editing one sentence regenerates only that `.wav` segment.
- **Scene-Level Video Cache:** Each rendered scene MP4 is keyed by `sha256(scene_spec + asset_sha256s + audio_sha256 + resolution + fps)`. Editing Scene 14 leaves Scenes 1–13 and 15+ untouched, cutting repeat render times by well over 50%.
