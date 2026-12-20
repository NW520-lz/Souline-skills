"""Standalone SoulLine Agent Skill command line entry point."""

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

import soulline_video as video


def read_job(path, *, collect=False):
    with path.open(encoding="utf-8-sig") as stream:
        job = json.load(stream)
    root = path.resolve().parent
    modality = job["modality"]
    if modality not in {"image", "video"}:
        raise ValueError("modality must be image or video")
    output = (root / job["output"]).resolve()
    suffix = ".png" if modality == "image" else ".mp4"
    if output.suffix.lower() != suffix:
        raise ValueError("output must end in " + suffix)
    if not output.is_relative_to(root):
        raise ValueError("output must stay inside the job directory")
    job["project_root"] = str(root)
    job["outputs"] = [str(output.relative_to(root))]
    job["handle_path"] = str(output.with_name(output.name + ".task.json"))
    if collect:
        return job, output, None, None
    if modality == "video":
        route, payload, _ = video.prepare_payload(job)
    else:
        import soulline_image as image

        params = job["parameters"]
        model = params.get("model")
        prompt = job.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt is required")
        if job.get("references") or job.get("reference_bindings"):
            raise ValueError("the image adapter supports text-to-image only")
        if model == image.BANANA and params.get("size") in {"1024x1024", "1536x1024", "1024x1536"}:
            route = "/images/generations"
            payload = {"model": model, "prompt": prompt, "size": params["size"], "n": 1, "response_format": "url"}
        elif model == image.MIDJOURNEY and params.get("ratio") == "3:2":
            route = "/videos"
            payload = {"model": model, "prompt": prompt, "aspect_ratio": params["ratio"]}
        else:
            raise ValueError("unsupported image model or size/ratio")
    return job, output, route, payload


def execute(job, output, collect):
    output.parent.mkdir(parents=True, exist_ok=True)
    if collect:
        return download(job, output, collect=True)
    lock = output.with_name(output.name + ".run.lock")
    with lock.open("xb"):
        pass
    try:
        return download(job, output, collect=False)
    finally:
        lock.unlink(missing_ok=True)


def download(job, output, collect):
    handle = Path(job["handle_path"])
    if output.exists():
        raise ValueError("output already exists; choose a new job output")
    if collect:
        if not handle.is_file():
            raise ValueError("task record is missing; check the platform task history")
        job["collect_provider_job_id"] = json.loads(handle.read_text(encoding="utf-8"))["provider_job_id"]
    elif handle.exists():
        raise ValueError("an existing task record was found; use collect")
    key = video.api_key()
    with tempfile.TemporaryDirectory(prefix="soulline-", dir=output.parent) as temp:
        job["output_root"] = temp
        if job["modality"] == "video":
            result = video.run_adapter(job, key)
        else:
            import soulline_image as image

            result = image.run(job, key)
        source = Path(result["outputs"][0]["source"])
        # Publish a complete file without replacing an existing result.
        os.link(source, output)
        return {"output": str(output), "provider_job_id": result.get("provider_job_id")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("models", "preview", "run", "collect"))
    parser.add_argument("job", nargs="?", type=Path)
    args = parser.parse_args()
    if args.command != "models" and args.job is None:
        parser.error("a job JSON file is required")
    try:
        if args.command == "models":
            records = video.json_request("/models", video.api_key())["data"]
            result = {"models": [item["id"] for item in records if isinstance(item.get("id"), str)]}
        else:
            job, output, route, payload = read_job(args.job, collect=args.command == "collect")
            if args.command == "preview":
                result = {"route": route, "request": payload, "output": str(output),
                          "references": job.get("references", []), "count": 1}
            else:
                result = execute(job, output, args.command == "collect")
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0
    except video.AdapterError as exc:
        print(json.dumps({"error": exc.details}, ensure_ascii=True), file=sys.stderr)
    except (OSError, ValueError, KeyError, ImportError, TypeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=True), file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
