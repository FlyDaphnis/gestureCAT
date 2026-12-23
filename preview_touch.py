"""Render the four live stroke responses without opening the camera."""

import subprocess
from math import sin
from pathlib import Path

import AppKit as A
import objc
import Quartz as Q

from cat_drawing import Canvas
from cat_model import SIZE, WIDTH, Cat
from cat_touch import LABELS, Touch
from touch_drawing import COLORS, draw_regions

CENTERS = {"head": (72, 76), "chin": (78, 50), "back": (46, 34), "tail": (22, 11)}
W, H = 336, 300
FPS = 30


def frame(canvas, pairs, i):
    ctx = Q.CGBitmapContextCreate(
        None, W * 3, H * 3, 8, W * 12, Q.CGColorSpaceCreateDeviceRGB(), Q.kCGImageAlphaPremultipliedLast
    )
    Q.CGContextScaleCTM(ctx, 3, 3)
    Q.CGContextSetInterpolationQuality(ctx, Q.kCGInterpolationNone)
    Q.CGContextSetRGBFillColor(ctx, 0.97, 0.96, 0.93, 1)
    Q.CGContextFillRect(ctx, ((0, 0), (W, H)))
    A.NSGraphicsContext.saveGraphicsState()
    A.NSGraphicsContext.setCurrentContext_(
        A.NSGraphicsContext.graphicsContextWithCGContext_flipped_(ctx, False)
    )
    for n, (key, (x, y)) in enumerate(CENTERS.items()):
        cat, touch = pairs[n]
        point = (x + 11 * sin(0.30 * i), y) if i < 35 and cat.state != "pet" else None
        hit = touch.update(cat, point, 1 / FPS)
        if hit:
            assert hit == key
            touch.react(cat, hit)
        cat.tick(1 / FPS, (0, 0, 500, 500), True)
        Q.CGContextSaveGState(ctx)
        Q.CGContextTranslateCTM(ctx, 24 + n % 2 * 168, 18 + (1 - n // 2) * 150)
        Q.CGContextSetRGBFillColor(ctx, *COLORS[key], 0.09)
        Q.CGContextFillRect(ctx, ((-19, -13), (158, 140)))
        Q.CGContextSetRGBFillColor(ctx, 0.2, 0.2, 0.3, 0.12)
        Q.CGContextFillEllipseInRect(ctx, ((10, 0), (89, 7)))
        Q.CGContextDrawImage(ctx, ((0, 0), (WIDTH, SIZE)), canvas.render(cat))
        if point:
            draw_regions(ctx, cat, touch)
        Q.CGContextSetRGBFillColor(ctx, *COLORS[key], 1)
        Q.CGContextFillEllipseInRect(ctx, ((30, 104), (8, 8)))
        label = A.NSString.stringWithString_(LABELS[key])
        label.drawAtPoint_withAttributes_(
            (44, 98),
            {
                A.NSFontAttributeName: A.NSFont.boldSystemFontOfSize_(15),
                A.NSForegroundColorAttributeName: A.NSColor.colorWithCalibratedWhite_alpha_(0.15, 1),
            },
        )
        Q.CGContextRestoreGState(ctx)
    A.NSGraphicsContext.restoreGraphicsState()
    img = Q.CGBitmapContextCreateImage(ctx)
    return bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(img)))


if __name__ == "__main__":
    canvas = Canvas()
    pairs = [(Cat(0, 0, right=True, roaming=False), Touch()) for _ in CENTERS]
    out = Path(__file__).with_name("docs") / "gesturecat-touch.gif"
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
            "-filter_complex",
            "fps=15,scale=672:600:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse=dither=none",
            "-loop",
            "0",
            str(out),
        ],
        stdin=subprocess.PIPE,
    ) as proc:
        for i in range(75):
            with objc.autorelease_pool():
                proc.stdin.write(frame(canvas, pairs, i))
    if proc.returncode or any(c.last_state != "pet" for c, _ in pairs):
        raise RuntimeError("Check the four stroke reactions")
