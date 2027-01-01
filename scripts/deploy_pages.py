#!/usr/bin/env python3
"""public/ 정적 사이트를 Cloudflare Pages 프로젝트(water-clock)에 직접 업로드한다.

환경변수
  CLOUDFLARE_API_TOKEN   Pages 편집 권한 토큰 (저장소에 값 없음)
  CLOUDFLARE_ACCOUNT_ID  Cloudflare 계정 ID
  CF_PAGES_PROJECT       Pages 프로젝트 이름 (기본: water-clock)

이 저장소는 Worker가 없다. 화면은 빌드 타임 스냅샷(public/data/water-clock.json)만 읽고,
GenRank API 키는 GitHub Actions 시크릿(snapshot.py --fetch)에만 쓴다.

실행: python3 scripts/deploy_pages.py
"""
import base64
import hashlib
import io
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.request
import uuid

BASE = "https://api.cloudflare.com/client/v4"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLIC = os.path.join(ROOT, "public")

TOKEN = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
ACCOUNT = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
PROJECT = os.environ.get("CF_PAGES_PROJECT", "water-clock").strip()


def api(method, path, body=None, ctype="application/json", token=None):
    req = urllib.request.Request(BASE + path, data=body, method=method)
    req.add_header("Authorization", "Bearer " + (token or TOKEN))
    if body is not None:
        req.add_header("Content-Type", ctype)
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return {"_http": e.code, "_body": e.read().decode(errors="ignore")[:1500]}


def collect_assets():
    files = []
    for dirpath, _dirs, names in os.walk(PUBLIC):
        for n in sorted(names):
            full = os.path.join(dirpath, n)
            rel = "/" + os.path.relpath(full, PUBLIC).replace(os.sep, "/")
            if rel in ("/_worker.js", "/_worker.bundle"):
                continue
            with open(full, "rb") as f:
                data = f.read()
            ct = mimetypes.guess_type(rel)[0] or "application/octet-stream"
            if rel.endswith(".html"):
                ct = "text/html; charset=utf-8"
            elif rel.endswith(".json"):
                ct = "application/json; charset=utf-8"
            elif rel.endswith(".js"):
                ct = "application/javascript; charset=utf-8"
            elif rel.endswith(".css"):
                ct = "text/css; charset=utf-8"
            elif rel.endswith(".svg"):
                ct = "image/svg+xml"
            elif rel.endswith(".xml"):
                ct = "application/xml; charset=utf-8"
            elif rel.endswith(".txt"):
                ct = "text/plain; charset=utf-8"
            files.append({"path": rel, "data": data, "ct": ct, "hash": hashlib.md5(data).hexdigest()})
    return files


def multipart(parts):
    boundary = "----cfa" + uuid.uuid4().hex
    buf = io.BytesIO()
    for name, val, ct, filename in parts:
        buf.write(("--" + boundary + "\r\n").encode())
        disp = 'Content-Disposition: form-data; name="%s"' % name
        if filename:
            disp += '; filename="%s"' % filename
        buf.write((disp + "\r\n").encode())
        if ct:
            buf.write(("Content-Type: " + ct + "\r\n").encode())
        buf.write(b"\r\n")
        buf.write(val if isinstance(val, bytes) else val.encode())
        buf.write(b"\r\n")
    buf.write(("--" + boundary + "--\r\n").encode())
    return buf.getvalue(), boundary


def main():
    if not TOKEN or not ACCOUNT:
        sys.exit("CLOUDFLARE_API_TOKEN · CLOUDFLARE_ACCOUNT_ID 환경변수가 필요합니다.")
    proj = api("GET", "/accounts/%s/pages/projects/%s" % (ACCOUNT, PROJECT))
    if not proj.get("success"):
        created = api("POST", "/accounts/%s/pages/projects" % ACCOUNT,
                      json.dumps({"name": PROJECT, "production_branch": "main"}).encode())
        if not created.get("success"):
            sys.exit("프로젝트 생성 실패: %s %s" % (created, proj.get("_body") or proj))
    jwt = api("GET", "/accounts/%s/pages/projects/%s/upload-token" % (ACCOUNT, PROJECT)).get("result", {}).get("jwt")
    if not jwt:
        sys.exit("업로드 토큰을 받지 못했습니다.")
    assets = collect_assets()
    missing = api("POST", "/pages/assets/check-missing",
                  json.dumps({"hashes": [a["hash"] for a in assets]}).encode(), token=jwt).get("result", [])
    missing_set = set(missing)
    payload = [{
        "key": a["hash"],
        "value": base64.b64encode(a["data"]).decode(),
        "metadata": {"contentType": a["ct"]},
        "base64": True,
    } for a in assets if a["hash"] in missing_set]
    if payload:
        up = api("POST", "/pages/assets/upload", json.dumps(payload).encode(), token=jwt)
        if not up.get("success"):
            sys.exit("에셋 업로드 실패: %s" % up)
    ups = api("POST", "/pages/assets/upsert-hashes",
              json.dumps({"hashes": [a["hash"] for a in assets]}).encode(), token=jwt)
    if not ups.get("success"):
        print("warn: upsert-hashes", ups, file=sys.stderr)
    manifest = {a["path"]: a["hash"] for a in assets}
    commit = os.environ.get("GITHUB_SHA", "")[:12] or "local"
    body, boundary = multipart([
        ("manifest", json.dumps(manifest), "application/json", None),
        ("branch", "main", "text/plain", None),
        ("commit_message", "deploy %s (%d files)" % (commit, len(assets)), "text/plain", None),
    ])
    res = api("POST", "/accounts/%s/pages/projects/%s/deployments" % (ACCOUNT, PROJECT),
              body, ctype="multipart/form-data; boundary=" + boundary)
    if not res.get("success"):
        sys.exit("배포 실패: %s %s" % (res.get("_http"), res.get("_body") or res))
    dep = res["result"]
    print(json.dumps({
        "url": dep.get("url"),
        "project_url": "https://%s.pages.dev" % PROJECT,
        "deployment_id": dep.get("id"),
        "files": len(assets),
        "stages": [s.get("name") + ":" + s.get("status") for s in dep.get("stages", [])] if dep.get("stages") else None,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
