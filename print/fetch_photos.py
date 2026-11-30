#!/usr/bin/env python3
"""日本語版ウィキペディアから各生薬の写真（記事の代表画像）とライセンス情報を取得する。

1. 生薬名の記事 → 無ければ基原植物名（例: マメ科クズの根 → クズ）の記事で代表画像を探す
2. 画像の作者・ライセンスを取得
3. サムネイルを photos/ に保存し、photos.json に出典をまとめる

photos_override.txt（任意）に「生薬名|記事名 または File:ファイル名」を書くと、その画像を優先する。
"""
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
API = "https://ja.wikipedia.org/w/api.php"
UA = "HerbBookletBuilder/1.0 (educational print booklet) python-urllib"
CA = "/root/.ccr/ca-bundle.crt"
CTX = ssl.create_default_context(cafile=CA) if os.path.exists(CA) else ssl.create_default_context()
OUT = HERE / "photos"
OUT.mkdir(exist_ok=True)


def get(url, binary=False, tries=10):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, context=CTX, timeout=40) as r:
                data = r.read()
            if not binary:
                txt = data.decode("utf-8")
                if txt.startswith("You are making too many"):
                    raise RuntimeError("rate limited")
                return json.loads(txt)
            return data
        except urllib.error.HTTPError as e:
            wait = min(int(e.headers.get("Retry-After") or 30), 180) + 5 * i
            print(f"  retry {i + 1} (HTTP {e.code}) wait {wait}s", file=sys.stderr)
            time.sleep(wait)
            continue
        except Exception as e:  # noqa
            wait = 5 * (i + 1)
            print(f"  retry {i + 1} ({e}) wait {wait}s", file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError(f"failed: {url}")


def api(**params):
    params.update(format="json", formatversion="2")
    return get(API + "?" + urllib.parse.urlencode(params))


def page_images(titles):
    """記事名 -> 画像ファイル名"""
    res = {}
    for i in range(0, len(titles), 50):
        chunk = titles[i:i + 50]
        d = api(action="query", titles="|".join(chunk), prop="pageimages", piprop="name",
                redirects=1)
        q = d.get("query", {})
        back = {}
        for m in q.get("normalized", []) + q.get("redirects", []):
            back[m["to"]] = back.get(m["from"], m["from"])
        for p in q.get("pages", []):
            if "pageimage" in p:
                src = p["title"]
                while src in back:
                    src = back[src]
                res[src] = p["pageimage"]
                res[p["title"]] = p["pageimage"]
        time.sleep(1.5)
    return res


def image_info(files):
    res = {}
    for i in range(0, len(files), 50):
        chunk = ["File:" + f for f in files[i:i + 50]]
        d = api(action="query", titles="|".join(chunk), prop="imageinfo",
                iiprop="url|extmetadata", iiurlwidth=330)
        q = d.get("query", {})
        norm = {m["to"]: m["from"] for m in q.get("normalized", [])}
        for p in q.get("pages", []):
            ii = (p.get("imageinfo") or [{}])[0]
            em = ii.get("extmetadata", {})

            def v(k):
                return re.sub(r"<[^>]+>", "", em.get(k, {}).get("value", "")).strip()
            name = norm.get(p["title"], p["title"])[5:]
            res[name] = dict(thumb=ii.get("thumburl"), page=ii.get("descriptionurl"),
                             artist=v("Artist")[:80], license=v("LicenseShortName"))
        time.sleep(1.5)
    return res


def plant_name(src):
    m = re.search(r"科([^\s（）の等・]+?)(?:の|等|類)", src)
    return m.group(1) if m else None


def main():
    rows = []
    for line in (HERE / "herbs_data.txt").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            p = line.split("|")
            rows.append((p[0], p[3]))

    override = {}
    ov = HERE / "photos_override.txt"
    if ov.exists():
        for line in ov.read_text(encoding="utf-8").splitlines():
            if "|" in line and not line.startswith("#"):
                k, v = line.split("|", 1)
                override[k.strip()] = v.strip()

    chosen = {}  # 生薬名 -> (ファイル名, どの記事から)
    # 上書き指定
    ov_titles = [v for v in override.values() if not v.startswith("File:")]
    ov_imgs = page_images(ov_titles) if ov_titles else {}
    for k, v in override.items():
        if v.startswith("File:"):
            chosen[k] = (v[5:], "指定")
        elif v in ov_imgs:
            chosen[k] = (ov_imgs[v], v)

    # 1) 生薬名の記事
    names = [n for n, _ in rows if n not in chosen]
    imgs = page_images(names)
    for n in names:
        if n in imgs:
            chosen[n] = (imgs[n], n)
    # 2) 基原植物名の記事
    rest = [(n, plant_name(s)) for n, s in rows if n not in chosen]
    plants = sorted({p for _, p in rest if p})
    imgs2 = page_images(plants)
    for n, p in rest:
        if p and p in imgs2:
            chosen[n] = (imgs2[p], p)

    files = sorted({f for f, _ in chosen.values()})
    info = image_info(files)

    old = {}
    pj = HERE / "photos.json"
    if pj.exists():
        old = json.loads(pj.read_text(encoding="utf-8"))
    result = {k: v for k, v in old.items() if (HERE / v["local"]).exists()}
    for i, (n, _) in enumerate(rows):
        if n not in chosen:
            print("画像なし:", n)
            continue
        fname, article = chosen[n]
        meta = info.get(fname, {})
        if not meta.get("thumb"):
            print("情報なし:", n, fname)
            continue
        ext = ".png" if meta["thumb"].lower().endswith(".png") else ".jpg"
        local = f"photos/{i:03d}{ext}"
        same = old.get(n, {}).get("file") == fname and (HERE / old[n]["local"]).exists()
        if same:
            local = old[n]["local"]
        else:
            url = meta["thumb"].split("?")[0].replace("://thumb.wikimedia.org/", "://upload.wikimedia.org/")
            try:
                (HERE / local).write_bytes(get(url, binary=True))
            except RuntimeError:
                print("取得失敗:", n, url)
                continue
            time.sleep(2.0)
        result[n] = dict(file=fname, article=article, local=local, **meta)
        pj.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")  # 途中保存
        print(f"{n}: {article} -> {fname} [{meta.get('license')}]")
    pj.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(result)}/{len(rows)} 件の画像を取得")


if __name__ == "__main__":
    main()
