"""Render the real greeting controller and sprite on a fixed fingertip path."""

import subprocess
from itertools import pairwise

import objc
import Quartz as Q

from cat_drawing import Canvas
from cat_greeting import DWELL
from cat_model import SIZE, WIDTH, Cat
from cat_motion import between, ease
from cat_touch import Touch
from preview_lift import FPS, OUT, TEAL, dot, finish, line, rect, surface, text
from touch_drawing import grip_ring

W, H, SCALE = 274, 148, 4
PATH = [
    (0, (140, 74)),
    (0.78, (95, 58)),
    (3.75, (95, 58)),
    (4.15, (129, 48)),
    (4.72, (102, 33)),
    (6.23, (102, 33)),
    (6.85, (140, 74)),
    (7, (140, 74)),
]
STEPS = [
    ("sniff", "闻手指", "在鼻尖前停一下"),
    ("nuzzle", "主动蹭手", "继续停住，让它靠近"),
    ("highfive", "指尖击掌", "在前爪前方停一下"),
]


def frames():
    dt = 1 / FPS
    cat = Cat(0, 0, right=True, roaming=False)
    canvas, touch = Canvas(), Touch()
    stage = "sniff"
    seen = set()
    for i in range(7 * FPS):
        with objc.autorelease_pool():
            t = i * dt
            for (start, a), (end, b) in pairwise(PATH):
                if t <= end:
                    point = between(a, b, ease((t - start) / (end - start)))
                    break
            cat.look_at(point, dt)
            if touch.update(cat, point, dt, finger=True):
                raise RuntimeError("An accidental stroke interrupted the demonstration")
            g = cat.greeting
            g.update(cat, touch.point, dt, finger=True)
            cat.tick(dt, (0, 0, 640, 480), hover=True)
            if g.phase:
                seen.add(g.phase)
                stage = g.phase
            elif t > 3.8:
                stage = "highfive"
            c = surface(W, H, SCALE)
            rect(c, 0, 0, 148, H, (0.90, 0.949, 0.924))
            line(c, (12, 29.5), (136, 29.5), (0.55, 0.72, 0.66), 0.55)
            text("GESTURECAT    /    01", 13, 129, 7, TEAL, True)
            text("指尖互动", 13, 10, 8, TEAL, True)
            Q.CGContextSaveGState(c)
            Q.CGContextTranslateCTM(c, 14, 25)
            Q.CGContextDrawImage(c, ((0, 0), (WIDTH, SIZE)), canvas.render(cat))
            if g.candidate:
                grip_ring(c, g.target, g.dwell / DWELL)
            if touch.point[0] < 134:
                Q.CGContextClipToRect(c, ((-14, 0), (148, 96)))
                dot(c, *touch.point, g.marker_radius, (1, 1, 1))
                dot(c, *touch.point, g.marker_radius - 2, (1, 0.18, 0.37))
            Q.CGContextRestoreGState(c)
            for j, (key, title, caption) in enumerate(STEPS):
                active = key == stage
                color = TEAL if active else (0.37, 0.43, 0.43)
                y = 112 - 43 * j
                if active:
                    rect(c, 148, y - 10, 2, 31, TEAL)
                text(f"0{j + 1}", 160, y + 3, 8, color, True)
                text(title, 178, y, 12, color, True)
                text(caption, 178, y - 13, 8, color)
            yield finish(c)
    if seen != {key for key, _, _ in STEPS}:
        raise RuntimeError(f"Unexpected preview phases: {seen}")


def main():
    base = ["ffmpeg", "-v", "error", "-y"]
    mp4 = str(OUT / "gesturecat-greeting.mp4")
    gif = str(OUT / "gesturecat-greeting.gif")
    with subprocess.Popen(
        base
        + [
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgba",
            "-s",
            f"{W * SCALE}x{H * SCALE}",
            "-r",
            str(FPS),
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-crf",
            "14",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            mp4,
        ],
        stdin=subprocess.PIPE,
    ) as proc:
        for data in frames():
            proc.stdin.write(data)
    if proc.returncode:
        raise RuntimeError("Failed to encode greetings")
    filters = "fps=20,scale=822:444:flags=area,split[a][b];[a]palettegen[p];[b][p]paletteuse=dither=none"
    subprocess.run(base + ["-i", mp4, "-filter_complex", filters, "-loop", "0", gif], check=True)


if __name__ == "__main__":
    main()
