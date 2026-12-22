#!/usr/bin/env python3
"""老照片 2.5D：给一张真实照片估深度，做出有前后层次的推镜/横移短视频。
用法: photo25d.py 照片.jpg 输出.mp4 [--sec 5] [--fps 60] [--size 1080x1920] [--focus 0.5,0.4]
      [--move push|left|right|orbit] [--strength 1.0] [--zoom 0.12] [--model dav2s.onnx] [--depth-out d.png]
只移动镜头，不改动照片里的人脸、表情和内容。
"""
import argparse, math, os, subprocess, sys
import cv2
import numpy as np

MODEL = os.path.join(os.environ.get("PHOTO25D_HOME", os.path.expanduser("~/.local/share/photo-25d")), "dav2s.onnx")
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


def depth_map(img, model):
    import onnxruntime as ort
    h, w = img.shape[:2]
    s = 518 / min(h, w)
    nw, nh = (max(14, round(v * s / 14) * 14) for v in (w, h))
    x = cv2.cvtColor(cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
    x = ((x.astype(np.float32) / 255 - MEAN) / STD).transpose(2, 0, 1)[None]
    sess = ort.InferenceSession(model, providers=["CPUExecutionProvider"])
    d = np.squeeze(sess.run(None, {sess.get_inputs()[0].name: x})[0]).astype(np.float32)
    lo, hi = np.percentile(d, (1, 99))
    return np.clip((d - lo) / max(hi - lo, 1e-6), 0, 1)      # 1 = 最近


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("photo"); a.add_argument("out")
    a.add_argument("--sec", type=float, default=5); a.add_argument("--fps", type=int, default=60)
    a.add_argument("--size", default="1080x1920"); a.add_argument("--focus", default="0.5,0.45")
    a.add_argument("--move", choices=("push", "left", "right", "orbit"), default="push")
    a.add_argument("--strength", type=float, default=1.0); a.add_argument("--zoom", type=float, default=0.12)
    a.add_argument("--model", default=os.environ.get("DEPTH_MODEL", MODEL))
    a.add_argument("--depth-out")
    o = a.parse_args()
    if not os.path.isfile(o.model):
        sys.exit("缺深度模型，先跑 setup.sh")
    img = cv2.imread(o.photo, cv2.IMREAD_COLOR)
    if img is None:
        sys.exit("读不了照片: " + o.photo)
    W, H = (int(v) for v in o.size.split("x"))
    fx, fy = (float(v) for v in o.focus.split(","))
    d = depth_map(img, o.model)
    # 先按画幅裁好，留出镜头移动的余量
    m = 1.07
    h, w = img.shape[:2]
    s = max(W * m / w, H * m / h)
    if s > 2.5:
        print(f"提醒: 照片要放大 {s:.1f} 倍，会糊，建议换更大的图或缩小画幅", file=sys.stderr)
    cw, ch = W * m / s, H * m / s
    x0 = min(max(fx * w - cw / 2, 0), w - cw); y0 = min(max(fy * h - ch / 2, 0), h - ch)
    PW, PH = round(W * m), round(H * m)
    M = np.float32([[PW / cw, 0, -x0 * PW / cw], [0, PH / ch, -y0 * PH / ch]])
    base = cv2.warpAffine(img, M, (PW, PH), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT_101)
    D = cv2.warpAffine(cv2.resize(d, (w, h), interpolation=cv2.INTER_CUBIC), M, (PW, PH), borderMode=cv2.BORDER_REPLICATE)
    # 近处边缘外扩再柔化，避免人物轮廓被撕开
    D = cv2.GaussianBlur(cv2.dilate(D, np.ones((9, 9), np.uint8)), (0, 0), 6).astype(np.float32)
    if o.depth_out:
        cv2.imwrite(o.depth_out, (np.clip(D, 0, 1) * 255).astype(np.uint8))
    pivot = float(D[int(PH * .3):int(PH * .7), int(PW * .3):int(PW * .7)].mean())
    gx, gy = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
    ox, oy = (PW - W) / 2, (PH - H) / 2
    amp = 0.022 * W * o.strength
    n = round(o.sec * o.fps)
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(o.fps),
                           "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", o.out], stdin=subprocess.PIPE)
    for i in range(n):
        t = i / max(n - 1, 1)
        e = t * t * (3 - 2 * t) * .6 + t * .4                    # 起停柔和，中间不停
        z, tx, ty = 1.0, 0.0, 0.0
        if o.move == "push": z = 1 + o.zoom * e; tx = amp * .5 * (e - .5)
        elif o.move == "orbit": z = 1 + o.zoom * .4 * e; tx = amp * math.cos(2 * math.pi * t); ty = amp * .5 * math.sin(2 * math.pi * t)
        else: tx = amp * 2 * (e - .5) * (1 if o.move == "left" else -1); z = 1 + o.zoom * .3
        cx = (gx - W / 2) / z + W / 2 + ox; cy = (gy - H / 2) / z + H / 2 + oy
        sx, sy = cx, cy
        for _ in range(3):                                       # 反向查找：近处多动、远处少动
            q = cv2.remap(D, sx, sy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) - pivot
            k = (z - 1) * .35 * q                                # 推镜时近处放大更快
            sx = cx + tx * q - (cx - PW / 2) * k; sy = cy + ty * q - (cy - PH / 2) * k
        ff.stdin.write(cv2.remap(base, sx, sy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101).tobytes())
    ff.stdin.close()
    if ff.wait():
        sys.exit("ffmpeg 编码失败")
    print(o.out)


if __name__ == "__main__":
    main()
