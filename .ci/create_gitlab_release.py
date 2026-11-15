#!/usr/bin/env python3
"""Tao GitLab Release qua Releases API / Create the GitLab Release via the Releases API.

Vi sao khong dung keyword `release:` cua GitLab CI / Why not the `release:` keyword:

1. gitlab-runner 19.6+ (SaaS) sinh buoc "step_release" dang
   `if command -v glab; then glab ...; else release-cli ...` — runner doi mot
   trong hai binary co SAN trong image chay job; image nho (python alpine)
   thuong khong co ca hai => exit 127. (Da gap thuc te o repo
   cloud-hermes-management, pipeline tag v0.1.0.)
   / gitlab-runner 19.6+ (SaaS) generates a release step of the form
   `if command -v glab; then glab ...; else release-cli ...` — the runner
   expects one of those binaries INSIDE the job image; slim images have
   neither => exit 127. (Hit live on cloud-hermes-management's v0.1.0 tag.)

2. Buoc do embed mo ta markdown vao script shell — cac backtick trong mo ta
   bi bash hieu la command substitution va duoc THUC THI.
   / That step embeds the markdown description into shell script code —
   backticks in the description are executed by bash as command substitution.

Goi Releases API truc tiep bang CI_JOB_TOKEN (header JOB-TOKEN) la duong dan
on dinh, khong phu thuoc release-cli/glab hoac ki tu dac biet trong mo ta.
/ Calling the Releases API directly with CI_JOB_TOKEN (JOB-TOKEN header) is
stable, independent of release-cli/glab and of special characters in the notes.

Chi dung stdlib — khong can package nao them / stdlib only — no extra packages.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

# Mo ta release song ngu / bilingual release notes
NOTES = """\
## Tiếng Việt

**hermes-plugin-carabiner** — plugin Hermes độc lập, kết nối các agent chuyên gia qua bộ nhớ cộng tác backed bởi Honcho (trí nhớ quan hệ có bằng chứng, không thay thế memory provider).

- Công cụ: `carabiner_record_feedback`, `carabiner_record_episode`, `carabiner_handoff_context`, `carabiner_context`, `carabiner_audit`, `carabiner_poll_kanban_events`, `carabiner_status`
- Tự động poll bảng `task_events` Kanban vào các tập cộng tác gọn — con trỏ JSON an toàn khi khởi động lại
- Ngữ cảnh bàn giao có phạm vi, tự chuyển sang `raw_search_fallback` khi Honcho chưa có representation
- Fail soft: khi Honcho không khả dụng, công cụ trả về lỗi JSON thay vì chặn vòng lặp agent
- Telemetry cục bộ chỉ metadata, giữ 7 ngày

Cài đặt:

```bash
git clone https://github.com/hitechcloudvn/hermes-plugin-carabiner.git ~/.hermes/plugins/hermes-plugin-carabiner
```

Cấu hình qua `.env` của từng profile Hermes (`CARABINER_BASE_URL`, `CARABINER_WORKSPACE`, `CARABINER_API_KEY`, ...) rồi khởi động lại gateway/worker. Xem README để biết chi tiết.

## English

**hermes-plugin-carabiner** — standalone Hermes plugin that connects specialist agents through Honcho-backed collaboration memory (evidence-backed relationship memory, does not replace the memory provider).

- Tools: `carabiner_record_feedback`, `carabiner_record_episode`, `carabiner_handoff_context`, `carabiner_context`, `carabiner_audit`, `carabiner_poll_kanban_events`, `carabiner_status`
- Automatically polls the durable Kanban `task_events` table into compact collaboration episodes — restart-safe JSON cursor
- Scoped handoff context, falling back to `raw_search_fallback` when Honcho has no representation yet
- Fail soft: when Honcho is unavailable, tools return JSON errors instead of blocking the agent loop
- Local metadata-only telemetry, 7-day retention

Install:

```bash
git clone https://github.com/hitechcloudvn/hermes-plugin-carabiner.git ~/.hermes/plugins/hermes-plugin-carabiner
```

Configure via each Hermes profile's `.env` (`CARABINER_BASE_URL`, `CARABINER_WORKSPACE`, `CARABINER_API_KEY`, ...) and restart gateways/workers. See the README for details.
"""


def api_call(method: str, url: str, token: str, payload: dict | None = None):
    """Moi goi API luon tra ve (status, body) — khong nem loi / never raises."""
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "JOB-TOKEN": token,
            "Content-Type": "application/json",
        },
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = resp.read().decode("utf-8", "replace")
            return resp.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(body) if body else {}
        except json.JSONDecodeError:
            parsed = {"raw": body}
        return e.code, parsed


def save_response(status: int, body: object) -> None:
    with open("release-response.json", "w", encoding="utf-8") as fh:
        json.dump({"http_status": status, "body": body}, fh, ensure_ascii=False, indent=2)


def main() -> int:
    if "--print" in sys.argv:
        # Che do kiem tra payload cuc bo / local payload inspection mode
        tag = os.environ.get("CI_COMMIT_TAG", "v0.0.0-print")
        print(json.dumps({"name": tag, "tag_name": tag, "description": NOTES},
                         ensure_ascii=False, indent=2))
        return 0

    api_v4 = os.environ["CI_API_V4_URL"]
    project_id = os.environ["CI_PROJECT_ID"]
    tag = os.environ["CI_COMMIT_TAG"]
    token = os.environ["CI_JOB_TOKEN"]

    payload = {"name": tag, "tag_name": tag, "description": NOTES}

    print(f"Creating GitLab release for tag {tag}")
    url = f"{api_v4}/projects/{project_id}/releases"
    status, body = api_call("POST", url, token, payload)

    # Release da ton tai (vi du chay lai pipeline) — cap nhat lai / already
    # exists (pipeline re-run): update in place instead of failing the job.
    if status in (409, 422):
        print(f"Release already exists (HTTP {status}) — updating via PUT")
        status, body = api_call("PUT", f"{url}/{tag}", token, payload)

    save_response(status, body)
    if 200 <= status < 300:
        print(f"Release created/updated: {body.get('_links', {}).get('self', url)}")
        return 0

    print(f"ERROR: release API returned HTTP {status}", file=sys.stderr)
    print(json.dumps(body, ensure_ascii=False, indent=2), file=sys.stderr)
    return 1


if __name__ == "__main__":
    # Dam bao stdout/stderr la UTF-8 ke ca khi locale la POSIX/ASCII (Docker)
    # / force UTF-8 stdout/stderr even under POSIX/ASCII locales (Docker)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, OSError):
            pass
    sys.exit(main())
