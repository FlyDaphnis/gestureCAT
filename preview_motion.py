"""Render an animated motion study using the same rig as the desktop pet."""
from pathlib import Path
import subprocess

import AppKit as A
import objc
import Quartz as Q

from cat_drawing import Canvas
from cat_model import Cat, DURATION, STRIDE, WALK_SPEED

WIDTH, HEIGHT, FPS = 960, 616, 24
OUTPUT = Path(__file__).with_name("docs") / "gesturecat-motion-v4.mp4"


def label(text, x, y, size, color):
    A.NSString.stringWithString_(text).drawAtPoint_withAttributes_(
        (x, y), {A.NSFontAttributeName: A.NSFont.boldSystemFontOfSize_(size),
                 A.NSForegroundColorAttributeName: A.NSColor.colorWithSRGBRed_green_blue_alpha_(*color, 1)})


def render(canvas, t):
    ctx = Q.CGBitmapContextCreate(None, WIDTH, HEIGHT, 8, 4*WIDTH,
        Q.CGColorSpaceCreateDeviceRGB(), Q.kCGImageAlphaPremultipliedLast)
    Q.CGContextSetInterpolationQuality(ctx, Q.kCGInterpolationNone)
    A.NSGraphicsContext.saveGraphicsState()
    A.NSGraphicsContext.setCurrentContext_(
        A.NSGraphicsContext.graphicsContextWithCGContext_flipped_(ctx, False))
    Q.CGContextSetRGBFillColor(ctx, .96, .94, .9, 1)
    Q.CGContextFillRect(ctx, ((0, 0), (WIDTH, HEIGHT)))
    ink, accent = (.16, .13, .2), (.62, .24, .29)
    label("GestureCat", 28, 549, 36, ink)
    label("V4   /   后腿蹬伸", 720, 556, 19, accent)
    Q.CGContextSetRGBFillColor(ctx, .77, .71, .68, 1)
    Q.CGContextFillRect(ctx, ((26, 337), (908, 2)))
    cat = Cat(0, 0, state="walk", elapsed=t, phase=t*WALK_SPEED/STRIDE % 1)
    Q.CGContextDrawImage(ctx, ((12+t*WALK_SPEED*2, 329), (240, 192)), canvas.render(cat))
    actions = [("watch", "抬头张望"), ("probe", "低头探爪"),
               ("pounce", "扑小球"), ("jump", "原地跃起")]
    for i, (action, title) in enumerate(actions):
        x = 24 + i*230
        Q.CGContextSetRGBFillColor(ctx, .87, .90, .89, 1)
        Q.CGContextAddPath(ctx, Q.CGPathCreateWithRoundedRect(((x, 24), (220, 284)), 14, 14, None))
        Q.CGContextFillPath(ctx)
        label(title, x+16, 264, 20, ink)
        cat = Cat(0, 0, state=action, elapsed=t % DURATION[action], jump_height=43)
        Q.CGContextSetRGBFillColor(ctx, .69, .75, .72, 1)
        Q.CGContextFillEllipseInRect(ctx, ((x+48, 43), (124, 10)))
        Q.CGContextDrawImage(ctx, ((x+10, 39+cat.display_y), (200, 160)), canvas.render(cat))
    A.NSGraphicsContext.restoreGraphicsState()
    return bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(Q.CGBitmapContextCreateImage(ctx))))


if __name__ == "__main__":
    canvas = Canvas()
    with subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo",
            "-pix_fmt", "rgba", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "-",
            "-vcodec", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(OUTPUT)], stdin=subprocess.PIPE) as encoder:
        for i in range(int(7.6 * FPS)):
            with objc.autorelease_pool():
                encoder.stdin.write(render(canvas, i/FPS))
    if encoder.returncode:
        raise SystemExit(encoder.returncode)
