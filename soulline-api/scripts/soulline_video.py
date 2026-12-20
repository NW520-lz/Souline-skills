"""SoulLine video adapter. Python 3.9+, stdlib only."""

import argparse
import http.client
import ipaddress
import json
import os
from pathlib import Path
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid


API = "https://api.soulnexus.top/v1"
KEY_FILE = Path(__file__).resolve().parents[1] / ".secrets" / "api-key"
POLL_INTERVAL = 5
POLL_TIMEOUT = 30 * 60
MAX_VIDEO_BYTES = 512 * 1024 * 1024
TASK_ID = re.compile(r"[A-Za-z0-9_-]{1,128}\Z")
PENDING = {"queued", "submitted", "pending", "running", "processing", "in_progress", "not_start"}
SUCCESS = {"completed", "success", "succeeded"}
FAILURE = {"failed", "failure", "error", "canceled", "cancelled", "expired", "timeout"}
MEDIA = {
    "image": (7, {
        ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".gif": "image/gif", ".webp": "image/webp", ".bmp": "image/bmp",
    }),
    "video": (30, {
        ".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime",
        ".m4v": "video/x-m4v", ".mkv": "video/x-matroska",
    }),
    "audio": (25, {
        ".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4",
        ".aac": "audio/aac", ".ogg": "audio/ogg", ".flac": "audio/flac", ".opus": "audio/opus",
    }),
}


class AdapterError(Exception):
    def __init__(self, code, category="provider_response", http_status=None, retryable=False):
        self.details = {
            "provider": "soulline", "category": category, "code": code, "retryable": retryable,
        }
        if http_status is not None:
            self.details["http_status"] = http_status


def public_https(url):
    if not isinstance(url, str):
        return False
    try:
        parsed = urllib.parse.urlsplit(url)
        host = parsed.hostname
    except ValueError:
        return False
    if parsed.scheme != "https" or not host or parsed.username is not None:
        return False
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        host = host.rstrip(".").lower()
        return "." in host and not host.endswith(".localhost")


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if req.get_method() != "GET" or not public_https(newurl):
            raise AdapterError("unsafe_redirect")
        # Authorization lives in unredirected_hdrs, which urllib omits on every redirect.
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def api_key():
    key = os.environ.get("SOULLINE_API_KEY", "").strip()
    if not key and KEY_FILE.is_file():
        key = KEY_FILE.read_text(encoding="utf-8-sig").strip()
    if not key:
        raise AdapterError("missing_soulline_api_key", "authentication")
    if any(not 33 <= ord(character) <= 126 for character in key):
        raise AdapterError("invalid_local_api_key", "authentication")
    return key


def request(url, key=None, *, body=None, content_type="application/json", timeout=45):
    req = urllib.request.Request(url, data=body)
    if body is not None:
        req.add_header("Content-Type", content_type)
    if key:
        req.add_unredirected_header("Authorization", "Bearer " + key)
    try:
        return urllib.request.build_opener(SafeRedirect()).open(req, timeout=timeout)
    except urllib.error.HTTPError as exc:
        with exc:
            status = exc.code
        categories = {
            400: "invalid_request", 401: "authentication", 403: "permission",
            408: "timeout", 429: "rate_limit",
        }
        category = categories.get(status, "server" if status >= 500 else "provider_response")
        raise AdapterError(
            "http_" + str(status), category, status,
            status in {408, 429} or status >= 500,
        ) from None
    except TimeoutError:
        raise AdapterError("request_timeout", "timeout", retryable=True) from None
    except (urllib.error.URLError, http.client.HTTPException):
        raise AdapterError("request_failed", "network", retryable=True) from None


def json_request(path, key, *, payload=None, body=None, content_type="application/json",
                 timeout=45, max_response_bytes=4 * 1024 * 1024):
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    with request(API + path, key, body=body, content_type=content_type, timeout=timeout) as response:
        raw = response.read(max_response_bytes + 1)
    if len(raw) > max_response_bytes:
        raise AdapterError("response_too_large")
    try:
        document = json.loads(raw)
    except (UnicodeError, ValueError):
        raise AdapterError("invalid_json_response") from None
    if not isinstance(document, dict) or document.get("error") or document.get("success") is False:
        raise AdapterError("provider_rejected_request")
    return document


def task_document(result):
    # The multi-reference query may use the gateway's TaskDto wrapper.
    data = result.get("data")
    if isinstance(data, dict) and (data.get("task_id") or data.get("status")):
        return data
    return result


def video_route(profile, reference_count):
    if profile == "multi_reference" and reference_count > 1:
        return "/video/generations"
    return "/videos"


def prepare_payload(job):
    parameters = job.get("parameters", {})
    model = parameters.get("model")
    prompt = job.get("prompt")
    profile = parameters.get("video_profile")
    bindings = job.get("reference_bindings", [])
    references = job.get("references", [])
    if not isinstance(model, str) or not model.strip() or not isinstance(prompt, str) or not prompt.strip():
        raise AdapterError("model_and_prompt_required", "invalid_request")
    fields = {
        "standard": ("seconds", "ratio", None),
        "media": ("duration", "aspect_ratio", "resolution"),
        "multi_reference": ("seconds", "aspect_ratio", "size"),
        "fixed_30s": ("seconds", "ratio", None),
    }
    if profile not in fields or len(bindings) != len(references):
        raise AdapterError("invalid_profile_or_reference_bindings", "invalid_request")

    supported_parameters = {"model", "video_profile", "duration", "ratio", "resolution", "prompt_language"}
    if profile == "media":
        supported_parameters.add("auto_face_mask")
    if set(parameters) - supported_parameters:
        raise AdapterError("unsupported_video_parameter", "invalid_request")

    route = video_route(profile, len(bindings))
    duration_field, ratio_field, resolution_field = fields[profile]
    if route == "/video/generations":
        duration_field, resolution_field = "duration", "resolution"

    body = {"model": model.strip(), "prompt": prompt}
    if "auto_face_mask" in parameters:
        if type(parameters["auto_face_mask"]) is not bool:
            raise AdapterError("invalid_auto_face_mask", "invalid_request")
        body["auto_face_mask"] = parameters["auto_face_mask"]
    seconds = parameters.get("duration")
    if profile == "fixed_30s" and seconds is None:
        seconds = 30
    if seconds is not None:
        if type(seconds) is not int or seconds <= 0 or (profile == "fixed_30s" and seconds != 30):
            raise AdapterError("invalid_duration", "invalid_request")
        body[duration_field] = seconds
    for name, field in (("ratio", ratio_field), ("resolution", resolution_field)):
        if name in parameters:
            if not field or not isinstance(parameters[name], str) or not parameters[name].strip():
                raise AdapterError("unsupported_or_invalid_" + name, "invalid_request")
            body[field] = parameters[name].strip()
    if profile == "fixed_30s" and len(bindings) > 9:
        raise AdapterError("too_many_reference_images", "invalid_request")

    root = Path(job["project_root"]).resolve()
    specs = []
    instructions = []
    counts = dict.fromkeys(MEDIA, 0)
    zh = str(parameters.get("prompt_language", "")).lower().startswith("zh")
    seedance = "seedance" in model.casefold()
    for order, (binding, relative) in enumerate(zip(bindings, references), 1):
        role = binding.get("role")
        kind = {"reference_image": "image", "reference_video": "video", "reference_audio": "audio"}.get(role)
        if (
            not kind or profile == "standard" or (profile != "media" and kind != "image")
            or binding.get("path") != relative or binding.get("order") != order
        ):
            raise AdapterError("unsupported_reference_role_or_order", "invalid_request")
        label = binding.get("label")
        may = binding.get("may_control")
        must_not = binding.get("must_not_control")
        if not label or not may or not must_not:
            raise AdapterError("missing_reference_semantics", "invalid_request")
        path = (root / relative).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise AdapterError("reference_file_unavailable", "invalid_request")
        cap, types = MEDIA[kind]
        mime = types.get(path.suffix.lower())
        if not mime or not 0 < path.stat().st_size <= cap * 1024 * 1024:
            raise AdapterError("unsupported_reference_file", "invalid_request")
        if profile == "fixed_30s" and mime not in {"image/png", "image/jpeg"}:
            raise AdapterError("fixed_30s_requires_jpeg_or_png", "invalid_request")
        counts[kind] += 1
        if seedance:
            name = "@" + {"image": "图片", "video": "视频", "audio": "音频"}[kind] + str(counts[kind])
        elif zh:
            name = {"image": "图像", "video": "视频", "audio": "音频"}[kind] + str(counts[kind])
        else:
            name = f"{kind.capitalize()} {counts[kind]}"
        if zh:
            instructions.append(f"{name}（{label}）可控制：{'、'.join(may)}。不得控制：{'、'.join(must_not)}。")
        else:
            instructions.append(f"{name} ({label}) may control: {', '.join(may)}. Must not control: {', '.join(must_not)}.")
        field = "image_references" if route == "/video/generations" else kind + "s"
        specs.append((field, path, mime, cap))
    if instructions:
        heading = "参考素材约束" if zh else "Reference constraints"
        body["prompt"] += "\n\n" + heading + "\n" + "\n".join(instructions)
    return route, body, specs


def upload_reference(key, path, mime, max_mb):
    boundary = uuid.uuid4().hex
    name = "reference" + path.suffix.lower()
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{name}"\r\n'
        f"Content-Type: {mime}\r\n\r\n"
    ).encode("ascii")
    with path.open("rb") as stream:
        data = stream.read(max_mb * 1024 * 1024 + 1)
    if not data or len(data) > max_mb * 1024 * 1024:
        raise AdapterError("unsupported_reference_file", "invalid_request")
    result = json_request(
        "/file/storage", key,
        body=head + data + f"\r\n--{boundary}--\r\n".encode("ascii"),
        content_type="multipart/form-data; boundary=" + boundary,
    )
    document = result.get("data")
    url = document.get("url") if isinstance(document, dict) else None
    if not public_https(url):
        raise AdapterError("invalid_uploaded_reference_url")
    return url


def record_handle(job, task_id):
    destination = Path(job["handle_path"])
    staged = destination.with_name("." + destination.name + "." + uuid.uuid4().hex)
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        staged.write_text(json.dumps({"provider_job_id": task_id}), encoding="utf-8")
        staged.replace(destination)
    except OSError:
        # The submitted task is still valid. Keep polling and return its id on success.
        try:
            staged.unlink(missing_ok=True)
        except OSError:
            pass


def resolve_video(route, task_id, key):
    path = route + "/" + urllib.parse.quote(task_id, safe="")
    deadline = time.monotonic() + POLL_TIMEOUT
    while time.monotonic() < deadline:
        try:
            task = task_document(json_request(path, key))
        except AdapterError as exc:
            if not exc.details["retryable"]:
                raise
            time.sleep(POLL_INTERVAL)
            continue
        status = str(task.get("status", "")).lower()
        if status in SUCCESS:
            if route == "/videos":
                return API + path + "/content", key
            url = task.get("url") or task.get("result_url") or task.get("upstream_url")
            if not public_https(url):
                raise AdapterError("missing_or_invalid_video_url")
            return url, None
        if status in FAILURE:
            raise AdapterError("video_task_failed")
        if status not in PENDING:
            raise AdapterError("unrecognized_video_task_status")
        time.sleep(POLL_INTERVAL)
    raise AdapterError("video_poll_timeout", "timeout", retryable=True)


def download_video(url, key, output_root):
    temporary = output_root / "result.part"
    final = output_root / "result.mp4"
    with request(url, key, timeout=120) as response, temporary.open("xb") as stream:
        first = response.read(16)
        if len(first) < 16 or first[4:8] != b"ftyp":
            raise AdapterError("invalid_mp4_response")
        stream.write(first)
        size = len(first)
        while True:
            block = response.read(1024 * 1024)
            if not block:
                break
            size += len(block)
            if size > MAX_VIDEO_BYTES:
                raise AdapterError("video_exceeds_download_limit")
            stream.write(block)
        expected = response.headers.get("Content-Length", "")
        if expected.isdigit() and size != int(expected):
            raise AdapterError("incomplete_download", "network", retryable=True)
    temporary.replace(final)
    return final


def run_adapter(job, key):
    outputs = job.get("outputs", [])
    if job.get("modality") != "video" or len(outputs) != 1 or Path(outputs[0]).suffix.lower() != ".mp4":
        raise AdapterError("one_mp4_output_required", "invalid_request")
    task_id = job.get("collect_provider_job_id")
    if task_id is not None:
        if not isinstance(task_id, str) or not TASK_ID.fullmatch(task_id):
            raise AdapterError("invalid_collection_task_id", "invalid_request")
        route = video_route(
            job["parameters"]["video_profile"], len(job.get("reference_bindings", [])),
        )
    else:
        route, payload, refs = prepare_payload(job)
        for field, path, mime, cap in refs:
            payload.setdefault(field, []).append(upload_reference(key, path, mime, cap))
        created = task_document(json_request(route, key, payload=payload))
        task_id = created.get("task_id") or created.get("id")
        if not isinstance(task_id, str) or not TASK_ID.fullmatch(task_id):
            raise AdapterError("missing_or_invalid_task_id")
        record_handle(job, task_id)
    url, download_key = resolve_video(route, task_id, key)
    output = download_video(url, download_key, Path(job["output_root"]))
    return {"provider_job_id": task_id, "outputs": [{"target": outputs[0], "source": str(output)}]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("models", "adapter"))
    args = parser.parse_args()
    try:
        key = api_key()
        if args.command == "models":
            records = json_request("/models", key).get("data")
            if not isinstance(records, list):
                raise AdapterError("invalid_model_list")
            result = {"models": [item["id"] for item in records if isinstance(item, dict) and isinstance(item.get("id"), str)]}
        else:
            result = run_adapter(json.load(sys.stdin.buffer), key)
    except AdapterError as exc:
        print(json.dumps({"error": exc.details}, ensure_ascii=True))
        return 1
    except (TimeoutError, http.client.IncompleteRead):
        exc = AdapterError("interrupted_response", "network", retryable=True)
        print(json.dumps({"error": exc.details}, ensure_ascii=True))
        return 1
    except (OSError, UnicodeError, ValueError, KeyError, TypeError, AttributeError):
        exc = AdapterError("invalid_local_input_or_storage", "invalid_request")
        print(json.dumps({"error": exc.details}, ensure_ascii=True))
        return 1
    print(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
