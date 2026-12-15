# GT Intel Studio Compositor & Remotion Evaluation

By default (`VIDEO_ENGINE=ffmpeg_chromium`), GT Intel Studio renders all scenes deterministically using Python Pillow/Matplotlib/SVG high-DPI engineering plates + single-frame FFmpeg 6.x filtergraphs (zero seat limits, MIT/Apache/GPL compatible).

## Optional Remotion Adapter

For teams holding a Remotion Company License (or qualifying for Remotion's individual/small-team free tier of ≤ 3 employees), `storyboard.json` maps 1:1 to Remotion `<Composition>` props (`scene_id`, `durationInFrames` at 25 fps, `graphic_mode`, `technical_annotations`, `audio_path`). This adapter is kept opt-in and disabled by default per `LICENSE_REGISTER.md` and `COST_POLICY.md`.
