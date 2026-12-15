# Architecture — GT Intel Studio

## 1. System Overview

GT Intel Studio is a local-first, autonomous documentary production platform designed to turn verified Porsche manufacturer press archives into 4K UHD engineering documentaries without manual video editing.

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    Next.js Production Dashboard (:3000)                 │
│  Model & Spec Selectors │ Pipeline State │ Storyboard │ QA │ Exports   │
└────────────────────────────────────┬────────────────────────────────────┘
                                     │ localhost REST + SSE
┌────────────────────────────────────▼────────────────────────────────────┐
│                    FastAPI Orchestrator & State Machine (:8718)         │
│  SQLite (data/studio.db) │ Content-Hash Cache │ Resource/Cost Guardrails│
├─────────────────────────────────────────────────────────────────────────┤
│  1. Archive Researcher    │  4. Scriptwriter      │  7. Audio Engineer  │
│  2. Asset Librarian       │  5. Director          │  8. Video Renderer  │
│  3. Tech Research Engineer│  6. Motion Graphics   │  9. Adversarial QA  │
└──────────────┬─────────────────────────┬──────────────────────┬─────────┘
               │                         │                      │
      ┌────────▼────────┐       ┌────────▼────────┐    ┌────────▼────────┐
      │ Porsche Archive │       │ Kokoro ONNX TTS │    │ Chromium/SVG +  │
      │ HTTP Allowlist  │       │ (-14 LUFS norm) │    │ FFmpeg 6.x 4K   │
      └─────────────────┘       └─────────────────┘    └─────────────────┘
```

## 2. Production State Machine

All jobs persist atomically in SQLite (`jobs` and `job_stage_runs` tables) with input SHA-256 hashes, output manifest paths, and recoverable checkpoints:

1. `QUEUED`
2. `DISCOVERING_SOURCES` (Agent 1)
3. `DOWNLOADING_ASSETS` (Agent 2)
4. `VERIFYING_ASSETS` (Agent 2)
5. `EXTRACTING_FACTS` (Agent 3)
6. `VALIDATING_FACTS` (Agent 3)
7. `WRITING_SCRIPT` (Agent 4)
8. `VERIFYING_SCRIPT` (Agent 4 / Cross-Check)
9. `BUILDING_STORYBOARD` (Agent 5)
10. `GENERATING_NARRATION` (Agent 7)
11. `GENERATING_GRAPHICS` (Agent 6)
12. `RENDERING_SCENES` (Agent 8)
13. `ASSEMBLING_MASTER` (Agent 8)
14. `RUNNING_QA` (Agent 9)
15. `CORRECTING_DEFECTS` (Bounded retry loop -> back to affected stage)
16. `READY_FOR_REVIEW`
17. `APPROVED` (Explicit human gate)
18. `EXPORTED`
19. `FAILED`

A job interrupted by crash, cancellation, or Windows restart resumes cleanly from the last completed checkpoint without re-downloading verified sources or re-rendering valid cached scenes.

## 3. Taxonomy Compatibility (`porsche-gt-intel`)

`configs/porsche_gt_taxonomy.v1.json` is directly compatible with `jw8289/porsche-gt-intel`. Every documentary configuration resolves against `variant_slug` (e.g. `982-718-cayman-gt4`, `981-cayman-gt4`, `992-1-gt3`), preserving `engine_code`, `displacement_cc`, `power_ps`, `available_transmissions`, and `porsche_type_code`.

## 4. Deterministic Rendering & Scene Caching

- Each storyboard scene computes a deterministic cache key:
  `scene_hash = sha256(scene_spec_json + asset_sha256_list + audio_wav_sha256 + resolution + fps + visual_identity_version)`
- Changing narration, graphic overlay, or framing in one scene invalidates **only that scene's cache entry**.
- Hardware encoders (`h264_nvenc`, `h264_qsv`, `h264_amf`, `hevc_nvenc`) are probed at startup via `ffmpeg -encoders` and smoke-tested, with automatic fallback to multi-threaded `libx264` software encoding.
