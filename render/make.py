#!/usr/bin/env python3
"""make.py - 에피소드 JSON을 읽어 쇼츠 영상(1080x1920, 30fps)을 만든다.

사용법 (저장소 맨 위 폴더에서):
    python render/make.py episodes/02_cleopatra.json             # out/02_cleopatra.mp4 생성
    python render/make.py episodes/02_cleopatra.json --preview 0 13 20   # 해당 초의 장면을 out/에 PNG로

필요한 것: Python 3, Pillow (pip install pillow), ffmpeg (PATH에 등록)
audio 항목의 mp3가 있으면 자동으로 합치고, 없으면 무음으로 만든다.
"""
import json, os, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
BG = (14, 19, 32)
COLORS = {"white": (245, 245, 240), "gold": (242, 193, 78), "blue": (120, 190, 255),
          "red": (255, 110, 100), "green": (120, 220, 150), "grey": (120, 128, 150)}
DIM = (60, 68, 90)

# 한글 굵은 글꼴 찾기: Windows → macOS → Linux 순서. JSON의 "font"로 직접 지정 가능.
FONT_CANDIDATES = [
    (r"C:\Windows\Fonts\malgunbd.ttf", 0), (r"C:\Windows\Fonts\malgun.ttf", 0),
    ("/System/Library/Fonts/AppleSDGothicNeo.ttc", 6),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc", 1),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 1),
]

def find_font(custom=None):
    if custom and os.path.exists(custom): return custom, 0
    for p, i in FONT_CANDIDATES:
        if os.path.exists(p): return p, i
    sys.exit("한글 글꼴을 찾지 못했습니다. JSON에 \"font\": \"글꼴 경로\"를 넣어주세요.")

def ease(x): x = max(0.0, min(1.0, x)); return 1 - (1 - x) ** 3
def prog(t, a, d=0.45): return ease((t - a) / d)
def col(name): return COLORS.get(name, COLORS["white"]) if isinstance(name, str) else tuple(name)
def mix(c, a): return tuple(int(BG[i] + (c[i] - BG[i]) * a) for i in range(3))


class Episode:
    def __init__(self, path):
        self.ep = json.load(open(path, encoding="utf-8-sig"))
        fp, idx = find_font(self.ep.get("font"))
        F = lambda s: ImageFont.truetype(fp, s, index=idx)
        self.f_cap, self.f_lbl, self.f_yr = F(84), F(40), F(46)
        self.f_tag, self.f_gap = F(34), F(56)
        self.dur = float(self.ep.get("duration") or max(c["end"] for c in self.ep["captions"]))
        tl = self.ep.get("timeline", [])
        if tl:
            ys = [p["year"] for p in tl]
            pad = (max(ys) - min(ys)) * 0.01 or 1
            self.y0, self.y1 = min(ys) - pad, max(ys) + pad
        self.first = None

    def X(self, year, x0=110, x1=970):
        return x0 + (year - self.y0) / (self.y1 - self.y0) * (x1 - x0)

    def tw(self, d, s, f): return d.textlength(s, font=f)

    def caption(self, d, t):
        for c in self.ep["captions"]:
            if c["start"] <= t < c["end"]:
                k = prog(t, c["start"], 0.18) if c["start"] > 0 else 1.0
                lines = [ln if ln and isinstance(ln[0], list) else [ln] for ln in c["lines"]]
                lh = 112
                y0 = 560 - len(lines) * lh / 2 + (1 - k) * 30
                for i, segs in enumerate(lines):
                    total = sum(self.tw(d, s, self.f_cap) for s, _ in segs)
                    x = (W - total) / 2
                    if total > W - 80:
                        print(f"※ 자막이 화면보다 넓습니다({int(total)}px): {''.join(s for s, _ in segs)}")
                    for s, cname in segs:
                        d.text((x + 4, y0 + i * lh + 5), s, font=self.f_cap, fill=(5, 8, 15))
                        d.text((x, y0 + i * lh), s, font=self.f_cap, fill=mix(col(cname), k))
                        x += self.tw(d, s, self.f_cap)

    def icon(self, d, kind, x, y, c, a, s=34):
        c = mix(c, a); s = s * (0.6 + 0.4 * a)
        if kind == "pyr":
            d.polygon([(x, y - s), (x - s, y + s * 0.7), (x + s, y + s * 0.7)], fill=c)
        elif kind == "moon":
            d.ellipse([x - s * .8, y - s * .8, x + s * .8, y + s * .8], fill=c)
            d.ellipse([x - s * .35, y - s * .95, x + s * 1.1, y + s * .6], fill=BG)
        elif kind == "star":
            d.regular_polygon((x, y, s * .9), 5, rotation=-18, fill=c)
        elif kind == "square":
            d.rectangle([x - s * .7, y - s * .7, x + s * .7, y + s * .7], fill=c)
        else:  # "cleo" 또는 기본: 이중 원
            d.ellipse([x - s * .8, y - s * .8, x + s * .8, y + s * .8], outline=c, width=7)
            d.ellipse([x - s * .3, y - s * .3, x + s * .3, y + s * .3], fill=c)

    def bracket(self, d, xa, xb, y, c, a, label):
        if a <= 0: return
        xm, half, c2 = (xa + xb) / 2, (xb - xa) / 2 * a, mix(c, a)
        d.line([(xm - half, y), (xm + half, y)], fill=c2, width=6)
        for xx in (xm - half, xm + half): d.line([(xx, y - 22), (xx, y)], fill=c2, width=6)
        d.text((xm - self.tw(d, label, self.f_gap) / 2, y + 20), label, font=self.f_gap, fill=c2)

    def frame(self, t):
        im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
        series = self.ep.get("series")
        if series:
            w = self.tw(d, series, self.f_tag)
            d.rounded_rectangle([60, 150, 60 + w + 44, 214], 14, fill=COLORS["gold"])
            d.text((82, 156), series, font=self.f_tag, fill=BG)
        self.caption(d, t)
        tl = self.ep.get("timeline", [])
        if not tl: return im
        Y = 1180
        t_line = tl[0]["at"] - 0.2
        # 훅 화면: 타임라인이 나오기 전, 처음과 끝 아이콘을 크게 'VS'로 보여줌
        a_hook = 1 - prog(t, t_line - 0.2, 0.4)
        if a_hook > 0 and len(tl) >= 2 and self.ep.get("hook_vs", True):
            self.icon(d, tl[0].get("icon"), 300, 1250, col(tl[0].get("color", "gold")), a_hook, s=150)
            self.icon(d, tl[-1].get("icon"), 780, 1250, col(tl[-1].get("color", "blue")), a_hook, s=150)
            d.text((540 - self.tw(d, "VS", self.f_gap) / 2, 1215), "VS", font=self.f_gap,
                   fill=mix(COLORS["grey"], a_hook))
        a_line = prog(t, t_line, 0.7)
        if a_line > 0:
            xe = 90 + (900) * a_line
            d.line([(90, Y), (xe, Y)], fill=DIM, width=8)
        for p in tl:
            a = prog(t, p["at"])
            if a <= 0: continue
            x, c = self.X(p["year"]), col(p.get("color", "gold"))
            d.ellipse([x - 16, Y - 16, x + 16, Y + 16], fill=mix(c, a))
            self.icon(d, p.get("icon"), x, Y - 120, c, a)
            for txt, f, yy, cc in ((p["label"], self.f_lbl, Y - 270, COLORS["white"]),
                                   (p.get("year_text", str(p["year"])), self.f_yr, Y - 215, c)):
                w = self.tw(d, txt, f)
                xx = min(max(x - w / 2, 40), W - 40 - w)
                d.text((xx, yy + (1 - a) * 20), txt, font=f, fill=mix(cc, a))
        for i, b in enumerate(self.ep.get("brackets", [])):
            self.bracket(d, self.X(b["from"]), self.X(b["to"]), Y + 70 + i * 150,
                         col(b.get("color", "gold")), prog(t, b["at"], 0.6), b["label"])
        return im

    def render(self, out):
        audio = self.ep.get("audio")
        has_audio = bool(audio) and os.path.exists(audio)
        if audio and not has_audio: print(f"※ 음성 파일이 없어 무음으로 만듭니다: {audio}")
        ain = ["-i", audio] if has_audio else ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        tmp = out[:-4] + ".tmp.mp4"
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", *ain, "-map", "0:v", "-map", "1:a",
               "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "160k", "-af", "apad", "-t", f"{self.dur}",
               "-movflags", "+faststart", tmp]
        try:
            p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        except FileNotFoundError:
            sys.exit("ffmpeg를 찾지 못했습니다. PowerShell에서 'winget install ffmpeg' 후 창을 새로 여세요.")
        first = self.frame(0.0)
        n = int(self.dur * FPS)
        for i in range(n):
            t = i / FPS
            im = self.frame(t)
            if t > self.dur - 0.6:  # 마지막 0.6초: 첫 화면으로 크로스페이드 → 루프
                im = Image.blend(im, first, ease((t - (self.dur - 0.6)) / 0.6))
            p.stdin.write(im.tobytes())
            if i % (FPS * 5) == 0: print(f"  렌더링 {t:4.0f}초 / {self.dur:.0f}초")
        p.stdin.close()
        if p.wait() != 0: sys.exit("ffmpeg 인코딩에 실패했습니다.")
        os.replace(tmp, out)
        print(f"완료: {out}  ({self.dur:.1f}초, 음성 {'있음' if has_audio else '없음'})")


def main():
    a = sys.argv[1:]
    if not a or not a[0].endswith(".json"): print(__doc__); sys.exit(1)
    ep = Episode(a[0])
    os.makedirs("out", exist_ok=True)
    name = ep.ep.get("id") or os.path.splitext(os.path.basename(a[0]))[0]
    if "--preview" in a:
        for s in a[a.index("--preview") + 1:]:
            path = os.path.join("out", f"{name}_{float(s):.1f}s.png")
            ep.frame(float(s)).save(path); print(f"미리보기: {path}")
        return
    ep.render(os.path.join("out", f"{name}.mp4"))

if __name__ == "__main__":
    main()
