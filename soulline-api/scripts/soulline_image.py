"""SoulLine image adapter for the standard Nano Banana and async Midjourney routes."""

import base64
from io import BytesIO
import json
from pathlib import Path
import sys
import time
from urllib.parse import quote

from PIL import Image, ImageOps

from soulline_video import (
    API, FAILURE, PENDING, SUCCESS, TASK_ID, AdapterError, api_key, json_request,
    public_https, record_handle, request, task_document,
)


PNG_LIMIT = 32 * 1024 * 1024
MIDJOURNEY = "Midjourney写实"
BANANA = "Nano-Banana-pro"


def image_bytes(url, key=None):
    with request(url, key, timeout=120) as response:
        data = response.read(PNG_LIMIT + 1)
    if not data or len(data) > PNG_LIMIT:
        raise AdapterError("invalid_image_response_size")
    return data


def standard_image(model, prompt, size, key):
    response = json_request(
        "/images/generations", key,
        payload={"model": model, "prompt": prompt, "size": size, "n": 1, "response_format": "url"},
        timeout=180,
        max_response_bytes=24 * 1024 * 1024,
    )
    images = response.get("data")
    if not isinstance(images, list) or len(images) != 1 or not isinstance(images[0], dict):
        raise AdapterError("expected_one_image")
    image = images[0]
    if public_https(image.get("url")):
        return image_bytes(image["url"])
    if "b64_json" in image:
        return base64.b64decode(image["b64_json"], validate=True)
    raise AdapterError("missing_image_result")


def task_image(job, prompt, ratio, key):
    task_id = job.get("collect_provider_job_id")
    if task_id is None:
        queued = task_document(json_request(
            "/videos", key,
            payload={"model": MIDJOURNEY, "prompt": prompt, "aspect_ratio": ratio},
        ))
        task_id = queued.get("task_id") or queued.get("id")
        if not isinstance(task_id, str) or not TASK_ID.fullmatch(task_id):
            raise AdapterError("missing_or_invalid_image_task_id")
        record_handle(job, task_id)
    if not isinstance(task_id, str) or not TASK_ID.fullmatch(task_id):
        raise AdapterError("invalid_image_collection_task_id", "invalid_request")
    endpoint = "/videos/" + quote(task_id, safe="")
    deadline = time.monotonic() + 900
    while time.monotonic() < deadline:
        try:
            task = task_document(json_request(endpoint, key))
        except AdapterError as exc:
            if not exc.details["retryable"]:
                raise
            time.sleep(5)
            continue
        status = str(task.get("status", "")).lower()
        if status in SUCCESS:
            url = task.get("url") or task.get("result_url")
            if public_https(url):
                return image_bytes(url), task_id
            return image_bytes(API + endpoint + "/content", key), task_id
        if status in FAILURE:
            raise AdapterError("image_task_failed")
        if status not in PENDING:
            raise AdapterError("unrecognized_image_task_status")
        time.sleep(5)
    raise AdapterError("image_poll_timeout", "timeout", retryable=True)


def run(job, key):
    outputs = job.get("outputs", [])
    if job.get("modality") != "image" or len(outputs) != 1 or Path(outputs[0]).suffix.lower() != ".png":
        raise AdapterError("one_png_output_required", "invalid_request")
    if job.get("references") or job.get("reference_bindings"):
        raise AdapterError("this_image_adapter_requires_no_reference_files", "invalid_request")

    parameters = job.get("parameters", {})
    model = parameters.get("model")
    prompt = job.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        raise AdapterError("missing_image_prompt", "invalid_request")
    if model == BANANA and not job.get("collect_provider_job_id"):
        size = parameters.get("size")
        if size not in {"1024x1024", "1536x1024", "1024x1536"}:
            raise AdapterError("unsupported_banana_image_size", "invalid_request")
        content, task_id = standard_image(model, prompt, size, key), None
    elif model == MIDJOURNEY:
        ratio = parameters.get("ratio")
        if ratio != "3:2":
            raise AdapterError("unsupported_preview_ratio", "invalid_request")
        content, task_id = task_image(job, prompt, ratio, key)
    else:
        raise AdapterError("unsupported_image_model", "invalid_request")

    path = Path(job["output_root"]) / "result.png"
    with Image.open(BytesIO(content)) as source:
        if source.format not in {"JPEG", "PNG", "WEBP"} or source.width * source.height > 40_000_000:
            raise AdapterError("unsupported_provider_image")
        image = ImageOps.exif_transpose(source)
        image.load()
        with path.open("xb") as output:
            image.save(output, format="PNG")
    result = {"outputs": [{"target": outputs[0], "source": str(path)}]}
    if task_id is not None:
        result["provider_job_id"] = task_id
    return result


def main():
    try:
        result = run(json.load(sys.stdin.buffer), api_key())
    except AdapterError as exc:
        result = {"error": exc.details}
    except TimeoutError:
        result = {"error": AdapterError("image_response_timeout", "timeout", retryable=True).details}
    except (OSError, ValueError, KeyError, TypeError, Image.DecompressionBombError):
        result = {"error": AdapterError("could_not_read_or_write_image").details}
    if "error" in result:
        result["error"]["provider"] = "soulline-image"
    print(json.dumps(result, ensure_ascii=True))
    return int("error" in result)


if __name__ == "__main__":
    raise SystemExit(main())
