---
name: soulline-api
description: Use the SoulLine API (api.soulnexus.top) to discover account-accessible models, generate images and asynchronous videos, bind supported reference media, and recover existing tasks. Use for actual media generation or SoulLine API integration.
license: MIT
compatibility: Python 3.9+ and network access; Pillow for image generation; a SoulLine API key.
---

# SoulLine API

Platform: [SoulLine](https://api.soulnexus.top). API base URL: `https://api.soulnexus.top/v1`.

Use `scripts/soulline.py` in this skill directory to query models, preview one image or video job, submit it, and collect asynchronous results. Resolve script paths against this skill directory. Job files can live in the user's own project.

## Execution workflow

1. Read the user's requested model and media type. Run `python <skill-dir>/scripts/soulline.py models` to query the account. Compare exact model IDs and parameters with the [official documentation](https://api.soulnexus.top/docs/quick-start), [video API](https://api.soulnexus.top/docs/video), and [video profile list](https://api.soulnexus.top/api/docs/video-models). Report an unavailable model or incompatible interface explicitly. Model visibility alone does not establish media type or successful generation.
2. Prepare one JSON job following [image example](examples/image.json) or [video example](examples/video.json). Set the actual model, supported parameters, prompt, and a new output path. Paths for output and reference files are relative to the job JSON's directory. Use an output file ending in `.png` or `.mp4` as appropriate. Install dependencies with `python -m pip install -r <skill-dir>/requirements.txt` if necessary.
3. Run `python <skill-dir>/scripts/soulline.py preview <job.json>`. Preview is offline. Show the model, prompt, reference files, quantity, route, parameters, and destination. Check current platform pricing and get the user's confirmation for paid generation before running the job.
4. Run `python <skill-dir>/scripts/soulline.py run <job.json>`. Return the generated local file and task ID when available. A job produces one result.
5. If an asynchronous job is interrupted, keep its original JSON and adjacent `<output>.task.json`; run `python <skill-dir>/scripts/soulline.py collect <job.json>` to retrieve the existing task. Check platform task history before resubmitting. A synchronous image response may not have a recoverable ID.

## Authentication

The user obtains a key at [SoulLine](https://api.soulnexus.top). Read it from `SOULLINE_API_KEY` or from `.secrets/api-key` inside the skill directory. Keep these out of shared jobs, source control, prompts, and output logs. Do not ask the user to paste a key into the conversation.

## Supported adapter routes

| Media | Adapter support |
| --- | --- |
| Image | `Nano-Banana-pro` → `/images/generations`, size `1024x1024`, `1536x1024`, `1024x1536` |
| Image (legacy) | `Midjourney写实` → async `/videos`, ratio `3:2`; use only if the account and current docs list that exact ID |
| Video `standard` | `/videos`, text only (`seconds`, `ratio`) |
| Video `media` | `/videos`, model-supported image/video/audio references (`duration`, `aspect_ratio`, `resolution`) |
| Video `multi_reference` | `/videos` with zero or one image (`seconds`, `aspect_ratio`, `size`); `/video/generations` with multiple images (`duration`, `aspect_ratio`, `resolution`) |
| Video `fixed_30s` | `/videos`, 30 seconds, JPG/PNG references (`seconds`, `ratio`) |

Profiles describe implemented request adapters, not a general guarantee that any model accepts these parameters. The image adapter handles text-to-image only. For video references, provide aligned `references` and `reference_bindings` in order, using `role` (`reference_image`, `reference_video`, `reference_audio`), `path`, `order`, `label`, `may_control`, and `must_not_control`. Confirm supported formats/limits in the [temporary storage docs](https://api.soulnexus.top/docs/file-storage). The adapter uploads local reference media to SoulLine temporary storage before submission. See [reference example](examples/video-reference.json); replace placeholder inputs with real user-approved files.

The scripts also expose a JSON-stdin adapter interface for production orchestration. The standalone CLI above is sufficient for an Agent that can read files and execute Python.
