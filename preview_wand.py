"""Reproducible two-attempt demo. No GUI or camera required."""

import argparse
import subprocess
from math import sin
from pathlib import Path

import objc
import Quartz as Q

from cat_drawing import Canvas
from cat_model import SIZE, WIDTH, Cat
from cat_wand import Wand
from wand_drawing import draw_frustration, draw_toy

OUT = Path(__file__).with_name("docs")
W, H, FPS = 320, 222, 30


def pointer(t):
    if t < 0.55:
        return (162 + 125 * t, 89 + 14 * sin(5 * t))
    if t < 1.6:
        return (225 + 14 * sin(t * 13), 94 + 5 * sin(t * 9))
    if t < 3.15:
        return (223, 91)
    if t < 3.8:
        return (219 - 180 * (t - 3.15), 95 + 9 * sin(t * 11))
    if t < 4.1:
        return (102, 95)
    return (248, 124)


def dodge(t):
    # Sweep across the cat, then whisk the feather away during each leap.
    turn = min(2, int(t / 2.65))
    u = t - turn * 2.65
    side = 1 if turn != 1 else -1
    x = 160 + side * (min(1, u / 0.46) * 65 if u < 1.0 else -99)
    return (x + 5 * sin(t * 9), 85 + 5 * sin(t * 8))


def frame(canvas, cat, wand, i, angry):
    t = i / FPS
    point = dodge(t) if angry else pointer(t)
    wand.tick(cat, 1 / FPS, (0, 0, W, H), point)
    ctx = Q.CGBitmapContextCreate(
        None, W * 3, H * 3, 8, 12 * W, Q.CGColorSpaceCreateDeviceRGB(), Q.kCGImageAlphaPremultipliedLast
    )
    Q.CGContextSetInterpolationQuality(ctx, Q.kCGInterpolationNone)
    Q.CGContextScaleCTM(ctx, 3, 3)
    Q.CGContextSetRGBFillColor(ctx, 0.98, 0.966, 0.93, 1)
    Q.CGContextFillRect(ctx, ((0, 0), (W, H)))
    Q.CGContextSetRGBFillColor(ctx, 0.90, 0.93, 0.87, 1)
    Q.CGContextFillRect(ctx, ((0, 0), (W, 50)))
    Q.CGContextSetRGBFillColor(ctx, 0.23, 0.24, 0.29, 0.12)
    Q.CGContextFillEllipseInRect(ctx, ((cat.x + 13, cat.y), (94, 8)))
    Q.CGContextSaveGState(ctx)
    Q.CGContextTranslateCTM(ctx, round(cat.x), round(cat.display_y))
    if cat.mirrored:
        Q.CGContextTranslateCTM(ctx, WIDTH, 0)
        Q.CGContextScaleCTM(ctx, -1, 1)
    image = canvas.render(cat, angry=wand.is_angry(cat))
    Q.CGContextDrawImage(ctx, ((0, 0), (WIDTH, SIZE)), image)
    Q.CGContextRestoreGState(ctx)
    Q.CGContextSaveGState(ctx)
    Q.CGContextTranslateCTM(ctx, round(cat.x), round(cat.display_y))
    draw_frustration(ctx, cat, wand)
    Q.CGContextRestoreGState(ctx)
    if wand.lure:
        draw_toy(ctx, wand.lure, wand, point, t)
    for r, color in [(6, (1, 1, 1)), (4.5, (0.94, 0.28, 0.47))]:
        Q.CGContextSetRGBFillColor(ctx, *color, 1)
        Q.CGContextFillEllipseInRect(ctx, ((point[0] - r, point[1] - r), (2 * r, 2 * r)))
    return bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(Q.CGBitmapContextCreateImage(ctx))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--angry", action="store_true", help="Demonstrate three misses and a walk-off")
    angry = parser.parse_args().angry
    if angry:
        W = 420
    name = "gesturecat-angry" if angry else "gesturecat-wand"
    canvas = Canvas()
    cat = Cat(40, 40, right=True)
    wand = Wand()
    states = set()
    with subprocess.Popen(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgba",
            "-s",
            f"{W * 3}x{H * 3}",
            "-r",
            str(FPS),
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "14",
            "-movflags",
            "+faststart",
            str(OUT / f"{name}.mp4"),
        ],
        stdin=subprocess.PIPE,
    ) as proc:
        for i in range((11 if angry else 6) * FPS):
            with objc.autorelease_pool():
                proc.stdin.write(frame(canvas, cat, wand, i, angry))
                if cat.state not in states:
                    print(i, cat.state)
                    states.add(cat.state)
    complete = (wand.finished and wand.misses == 3) if angry else {"catch", "search"} <= states
    if proc.returncode or not complete:
        raise RuntimeError(f"Incomplete demo, misses={wand.misses}, finished={wand.finished}")
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-i",
            str(OUT / f"{name}.mp4"),
            "-filter_complex",
            "fps=15,scale=640:-2:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse=dither=none",
            "-loop",
            "0",
            str(OUT / f"{name}.gif"),
        ],
        check=True,
    )
