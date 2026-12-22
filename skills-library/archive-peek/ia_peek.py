#!/usr/bin/env python3
"""互联网档案馆影像：不下载整片，直接远程看目录图、远程剪一小段。只用标准库 + ffmpeg。
  ia_peek.py find "关键词(英文)" [--n 15] [--from 1920 --to 1990] [--trusted]   搜片，列出编号/年份/许可
  ia_peek.py sheet <编号> 目录图.jpg [--n 24] [--start 秒 --end 秒]            远程抽帧拼成带时间的目录图
  ia_peek.py cut   <编号> <起点秒> <时长秒> 输出.mp4                          远程剪一段，旁边写 .source.json 出处
许可字段是上传者自己填的，用之前要打开详情页核实。
"""
import argparse, concurrent.futures as cf, json, os, subprocess, sys, tempfile, urllib.parse, urllib.request

UA = {"User-Agent": "archive-film-research/1.0"}
TRUSTED = "(prelinger OR fedflix OR nasa OR usgovfilms OR newsandpublicaffairs)"


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
        return json.load(r)


def item(i, best=False):
    """best=False 取小的 mp4 看目录；best=True 取画质最好的文件来剪。"""
    d = get("https://archive.org/metadata/" + urllib.parse.quote(i))
    if not d.get("files"):
        sys.exit("没有这个编号: " + i)
    ext = (".mp4", ".mpeg", ".mpg", ".mov", ".avi", ".mkv") if best else (".mp4",)
    v = [f for f in d["files"] if f["name"].lower().endswith(ext) and "hevc" not in f["name"].lower()
         and int(f.get("size", 0)) < 8e9]                      # 跳过几十 GB 的母版
    if not v:
        sys.exit("这一条没有可远程读取的视频，打开详情页手动选: https://archive.org/details/" + i)
    v.sort(key=lambda f: (int(f.get("height") or 0), int(f.get("size", 0))), reverse=best)
    m = d["metadata"]
    if any(w in (i + json.dumps(m)).lower() for w in ("periscope", "buyout", "stock footage")) or i.lower().endswith("vwr"):
        print("注意: 可能是素材公司的带水印预览版，不能用，找同名的干净版本", file=sys.stderr)
    return m, v[0], "https://archive.org/download/%s/%s" % (urllib.parse.quote(i), urllib.parse.quote(v[0]["name"]))


def secs(f, url):
    try:
        return float(f["length"])
    except (KeyError, ValueError):
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", url],
                                    capture_output=True, text=True, check=True).stdout)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    a = s.add_parser("find"); a.add_argument("q"); a.add_argument("--n", type=int, default=15)
    a.add_argument("--from", dest="y0"); a.add_argument("--to", dest="y1"); a.add_argument("--trusted", action="store_true")
    a = s.add_parser("sheet"); a.add_argument("id"); a.add_argument("out"); a.add_argument("--n", type=int, default=24)
    a.add_argument("--start", type=float, default=0); a.add_argument("--end", type=float)
    a = s.add_parser("cut"); a.add_argument("id"); a.add_argument("ss", type=float); a.add_argument("t", type=float); a.add_argument("out")
    o = p.parse_args()

    if o.cmd == "find":
        q = f"mediatype:movies AND ({o.q})"
        if o.trusted: q += " AND collection:" + TRUSTED
        if o.y0 or o.y1: q += f" AND year:[{o.y0 or 1890} TO {o.y1 or 2100}]"
        u = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode({"q": q, "rows": o.n, "output": "json"})
        r = get(u + "".join("&fl[]=" + f for f in ("identifier", "title", "year", "licenseurl")))["response"]
        print("共", r["numFound"], "条")
        for x in r["docs"]:
            print(x["identifier"], "|", str(x.get("title"))[:90], "|", x.get("year"), "|", x.get("licenseurl") or "许可未标")
        return

    meta, f, url = item(o.id, best=o.cmd == "cut")
    if o.cmd == "cut":
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(o.ss), "-i", url, "-t", str(o.t), "-vf", "scale=trunc(iw*sar/2)*2:ih,setsar=1", "-c:v", "libx264", "-crf", "16",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", o.out], check=True)
        with open(o.out + ".source.json", "w", encoding="utf-8") as w:
            json.dump({"title": meta.get("title"), "date": meta.get("date"), "license": meta.get("licenseurl"),
                       "collection": meta.get("collection"), "page": "https://archive.org/details/" + o.id,
                       "file": f["name"], "in": o.ss, "sec": o.t}, w, ensure_ascii=False, indent=1)
        print(o.out, "| 用的文件:", f["name"], "| 老 MPEG 的时间点可能差一两秒，剪完看一眼"); return

    end = o.end or secs(f, url)
    times = [o.start + (end - o.start) * (k + .5) / o.n for k in range(o.n)]
    print(meta.get("title"), "|", meta.get("date"), "| 许可:", meta.get("licenseurl") or "未标", "|", f["name"], "|", round(end), "秒")
    with tempfile.TemporaryDirectory() as tmp:
        def grab(k):
            dst = f"{tmp}/{k:03d}.jpg"
            for _ in range(2):
                try:
                    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{times[k]:.2f}", "-i", url, "-frames:v", "1", "-vf",
                                    "scale=320:240:force_original_aspect_ratio=decrease,pad=320:240:(ow-iw)/2:(oh-ih)/2",
                                    dst], timeout=60, capture_output=True)
                except subprocess.TimeoutExpired:
                    continue
                if os.path.exists(dst): return True
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=320x240", "-frames:v", "1", dst])
            return False
        with cf.ThreadPoolExecutor(3) as ex:                    # 只开 3 路，别给档案馆添压力
            ok = list(ex.map(grab, range(o.n)))
        cols = 6; rows = -(-o.n // cols)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{tmp}/%03d.jpg", "-vf", f"tile={cols}x{rows}:padding=4", "-frames:v", "1", o.out], check=True)
    for r in range(rows):
        print(f"第{r+1}行:", "  ".join(f"{t:.0f}s" for t in times[r * cols:(r + 1) * cols]))
    if not all(ok): print("红格 = 没取到的帧")
    print(o.out)


if __name__ == "__main__":
    main()
