"""Generate the pose sheet and a deterministic pickup, swing and landing demo."""

import subprocess
from itertools import pairwise
from math import radians
from pathlib import Path

import AppKit as A
import objc
import Quartz as Q

from cat_drawing import Canvas, tail_room
from cat_lift import Lift
from cat_model import HEADROOM, SIZE, WIDTH, Cat
from cat_motion import between, blend_pose, ease, hanging_pose, landing_pose, pose
from touch_drawing import grip_ring

OUT = Path(__file__).with_name("docs")
H = SIZE + HEADROOM
BG = (0.976, 0.972, 0.949)
INK = (0.126, 0.155, 0.194)
TEAL = (0.006, 0.414, 0.374)
MUTE = (0.295, 0.376, 0.39)
RED = (0.82, 0.29, 0.158)
FPS = 30
W, V = 480, 338


def surface(w, h, scale):
    ctx = Q.CGBitmapContextCreate(
        None,
        w * scale,
        h * scale,
        8,
        w * scale * 4,
        Q.CGColorSpaceCreateDeviceRGB(),
        Q.kCGImageAlphaPremultipliedLast,
    )
    Q.CGContextScaleCTM(ctx, scale, scale)
    Q.CGContextSetInterpolationQuality(ctx, Q.kCGInterpolationNone)
    A.NSGraphicsContext.saveGraphicsState()
    A.NSGraphicsContext.setCurrentContext_(
        A.NSGraphicsContext.graphicsContextWithCGContext_flipped_(ctx, False)
    )
    rect(ctx, 0, 0, w, h, BG)
    return ctx


def finish(ctx):
    A.NSGraphicsContext.restoreGraphicsState()
    img = Q.CGBitmapContextCreateImage(ctx)
    return bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(img)))


def rect(ctx, x, y, w, h, col):
    Q.CGContextSetRGBFillColor(ctx, *col, 1)
    Q.CGContextFillRect(ctx, ((x, y), (w, h)))


def line(ctx, a, b, col, w=1):
    Q.CGContextSetRGBStrokeColor(ctx, *col, 1)
    Q.CGContextSetLineWidth(ctx, w)
    Q.CGContextMoveToPoint(ctx, *a)
    Q.CGContextAddLineToPoint(ctx, *b)
    Q.CGContextStrokePath(ctx)


def dot(ctx, x, y, r, col):
    Q.CGContextSetRGBFillColor(ctx, *col, 1)
    Q.CGContextFillEllipseInRect(ctx, ((x - r, y - r), (2 * r, 2 * r)))


def text(s, x, y, size=12, col=INK, bold=False):
    font = A.NSFont.boldSystemFontOfSize_ if bold else A.NSFont.systemFontOfSize_
    A.NSString.stringWithString_(s).drawAtPoint_withAttributes_(
        (x, y),
        {
            A.NSFontAttributeName: font(size),
            A.NSForegroundColorAttributeName: A.NSColor.colorWithCalibratedRed_green_blue_alpha_(
                *col, 1
            ),
        },
    )


def draw_cat(ctx, canvas, cat, x, y, scale=1):
    y -= scale * tail_room(cat.lift_pose)
    Q.CGContextDrawImage(ctx, ((round(x), round(y)), (WIDTH * scale, H * scale)), canvas.render(cat))


def sheet(canvas):
    c = Cat(0, 0, right=True)
    rest = pose(c)
    hang = hanging_pose(0.43, clearance=0)
    a = radians(24)
    frames = [
        ("等待捏合", "肩背为抓取区", rest, 0),
        ("肩胸提起", "后脚仍然着地", blend_pose(rest, hang, 0.47), 0),
        ("后爪离地", "收肩低头，两只前爪向内扣", hanging_pose(0.25, clearance=5), 5),
        ("交替蹬腿", "一只屈起，另一只向下蹬", hanging_pose(1.49), 27),
        (
            "向右拖动",
            "头向右偏，后腿和尾尖向左摆",
            hanging_pose(
                0.42, -a * 0.65, -a * 0.84, -a * 0.85, fore_angle=-a * 0.76, head_turn=0.9, gaze=1
            ),
            24,
        ),
        (
            "向左拖动",
            "视线向左，头随之转向",
            hanging_pose(0.5, a * 0.6, a, a * 0.8, fore_angle=a * 0.85, head_turn=-0.9, gaze=-1),
            24,
        ),
        ("伸爪迎地", "腰背转平，四爪落向地面", landing_pose(), 9),
        ("屈腿缓冲", "脚底固定，肩髋下沉", landing_pose(8, 8), 0),
    ]
    ctx = surface(928, 634, 2)
    text("GESTURECAT      /      MOTION STUDY     03", 28, 595, 13, TEAL, True)
    text("隔空拎猫", 26, 544, 33, INK, True)
    text("提起、横摆与落地", 188, 550, 18, TEAL, True)
    for x, col, desc in [(661, TEAL, "肩胸"), (734, RED, "髋部"), (803, MUTE, "脚底线")]:
        if col == MUTE:
            line(ctx, (x - 5, 563), (x + 9, 563), col, 1.4)
        else:
            dot(ctx, x, 563, 4, col)
        text(desc, x + 15, 554, 12, MUTE)
    line(ctx, (28, 533), (900, 533), INK, 1.25)
    for i, (name, desc, p, dy) in enumerate(frames):
        x = 28 + (i % 4) * 221
        y = 295 - (i // 4) * 249
        rect(ctx, x, y + 35, 208, 167, (0.897, 0.943, 0.924) if i in (3, 4, 5) else (0.935, 0.937, 0.91))
        text(f"{i + 1:02}", x, y + 207, 16, TEAL, True)
        text(name, x + 32, y + 207, 15, INK, True)
        text(desc, x + 1, y + 10, 12, MUTE)
        c.lift_pose = p
        line(ctx, (x + 15, y + 40), (x + 193, y + 40), (0.59, 0.66, 0.63), 0.8)
        ox, oy = x + 24, y + 34 + dy
        draw_cat(ctx, canvas, c, ox, oy, 4 / 3)

        def xy(v, ox=ox, oy=oy):
            return (ox + 4 * v[0] / 3, oy + 4 * v[1] / 3)

        # Move the guide beside the silhouette so it never covers the lowered face.
        shift = -50 if p.dangling > 0.4 else 0

        def guide(v, shift=shift, xy=xy):
            a, b = xy(v)
            return (a + shift, b)

        line(ctx, guide(p.shoulder), guide(p.hip), (0.42, 0.59, 0.54), 1)
        for joint, color in ((p.shoulder, TEAL), (p.hip, RED)):
            if shift:
                a, b = guide(joint)
                line(ctx, (a, b), (a + 15, b), color, 0.8)
            dot(ctx, *guide(joint), 4, BG)
            dot(ctx, *guide(joint), 2.9, color)
    line(ctx, (28, 40), (900, 40), (0.71, 0.78, 0.75))
    text("录屏动作参考   00:24.88 – 00:27.86    /    00:38.21 – 00:38.74", 28, 12, 12, MUTE)
    text("08   /   桌宠实际关节绘制", 750, 12, 12, TEAL, True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgba",
            "-s",
            "1856x1268",
            "-i",
            "-",
            "-frames:v",
            "1",
            str(OUT / "gesturecat-lift-poses.png"),
        ],
        input=finish(ctx),
        check=True,
    )


def pointer(t):
    keys = [
        (0, (124, 66)),
        (0.73, (124, 66)),
        (1.33, (124, 202)),
        (1.66, (124, 202)),
        (2.25, (346, 215)),
        (2.74, (346, 215)),
        (3.45, (151, 200)),
        (3.88, (151, 200)),
        (4.4, (272, 208)),
        (5.12, (272, 208)),
        (5.62, (358, 236)),
        (7, (358, 236)),
    ]
    for (t0, a), (t1, b) in pairwise(keys):
        if t <= t1:
            return between(a, b, ease((t - t0) / (t1 - t0)))


def video(canvas):
    c = Cat(74, 26, right=True, roaming=False)
    lift = Lift()
    seen = set()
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
            f"{W * 2}x{V * 2}",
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
            str(OUT / "gesturecat-lift.mp4"),
        ],
        stdin=subprocess.PIPE,
    ) as proc:
        for i in range(7 * FPS):
            with objc.autorelease_pool():
                t = i / FPS
                pt = pointer(t)
                if i == 14:
                    assert lift.begin(c, pt, "finger", t)
                if i == 153:
                    lift.release(t)
                if i < 153:
                    lift.move(c, pt, t)
                lift.tick(c, 1 / FPS, (0, 0, W, V), t)
                seen.add(lift.phase)
                ctx = surface(W, V, 2)
                rect(ctx, 0, 0, W, 30, (0.86, 0.918, 0.877))
                text("GESTURECAT     /     03", 20, 308, 11, TEAL, True)
                label = {
                    None: "等待捏合" if i < 14 else "恢复坐姿",
                    "pending": "捏住肩背",
                    "lift": "肩胸提起",
                    "hang": "惯性摆动" if t > 1.66 else "自然悬垂",
                    "fall": "松手下落",
                    "land": "屈腿缓冲",
                }[lift.phase]
                text(label, 392, 304, 15, INK, True)
                line(ctx, (20, 295), (460, 295), (0.74, 0.81, 0.77), 0.7)
                radius = 43 - 17 * min(1, (c.y - 26) / 110)
                Q.CGContextSetRGBFillColor(ctx, 0.19, 0.22, 0.29, 0.16 if c.y < 44 else 0.08)
                Q.CGContextFillEllipseInRect(ctx, ((c.x + 60 - radius, 26), (2 * radius, 8)))
                draw_cat(ctx, canvas, c, c.x, c.y)
                if i < 153 and lift.phase in (None,"pending"):
                    grip_ring(ctx, pt, min(1, max(0.08, (t - 14 / FPS) / 0.22)))
                radius = 2.5 if lift.phase in ("lift","hang") else 4.4
                dot(ctx, *pt, radius+1.5, (1, 1, 1))
                dot(ctx, *pt, radius, (0.96, 0.25, 0.49))
                proc.stdin.write(finish(ctx))
    assert proc.returncode == 0 and len(seen) == 6 and not lift.active, seen
    for name, args, filters in [
        ("lift", [], "fps=18,scale=720:-2"),
        (
            "lift-landing",
            ["-ss", "4.96", "-t", "1.26"],
            "setpts=3*PTS,fps=24,crop=520:544:240:132,scale=520:544",
        ),
    ]:
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                *args,
                "-i",
                str(OUT / "gesturecat-lift.mp4"),
                "-filter_complex",
                filters + ",split[a][b];[a]palettegen[p];[b][p]paletteuse=dither=none",
                "-loop",
                "0",
                str(OUT / f"gesturecat-{name}.gif"),
            ],
            check=True,
        )


def suspension_frames(canvas):
    """Follow the grip during pickup so joint lag is visible up close."""
    c = Cat(180, 26, right=True, roaming=False)
    lift = Lift()
    area = (0, 0, 520, 360)
    if not lift.begin(c, (229, 66), "mouse", -0.25):
        raise RuntimeError("Could not grip the shoulder for the close-up")
    # Warm up the pickup before showing a complete suspended cycle.
    warmup = round(2.4 * FPS)
    for i in range(warmup):
        lift.move(c, (229, 210), i / FPS)
        lift.tick(c, 1 / FPS, area, i / FPS)
    offsets = [
        (0.0, 0),
        (0.3, 0),
        (1.0, -122),
        (2.1, 122),
        (2.85, 0),
        (5.3, 0),
        (5.86, -110),
        (6.48, 65),
        (7.05, 0),
        (8.9, 0),
    ]
    for i in range(round(8.9 * FPS)):
        with objc.autorelease_pool():
            ctx = surface(120, 120, 4)
            t = i / FPS
            for (t0, start), (t1, end) in pairwise(offsets):
                if t <= t1:
                    dx = start + (end - start) * ease((t - t0) / (t1 - t0))
                    break
            now = (warmup + i) / FPS
            lift.move(c, (229 + dx, 210), now)
            lift.tick(c, 1 / FPS, area, now)
            draw_cat(ctx, canvas, c, -7, 17)
            yield finish(ctx)


def seated_frames(canvas):
    """A full idle cycle, with a baseline at the bottom of the paws."""
    c = Cat(0, 0, right=True, roaming=False)
    for i in range(4 * FPS):
        with objc.autorelease_pool():
            c.elapsed = i / FPS
            ctx = surface(120, 120, 4)
            rect(ctx, 0, 0, 120, 21.5, (0.893, 0.934, 0.904))
            line(ctx, (7, 21.5), (113, 21.5), (0.65, 0.76, 0.69), 0.5)
            draw_cat(ctx, canvas, c, 14, 17)
            yield finish(ctx)


def closeup(name, frames):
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
            "480x480",
            "-r",
            str(FPS),
            "-i",
            "-",
            "-filter_complex",
            "fps=20,split[a][b];[a]palettegen[p];[b][p]paletteuse=dither=none",
            "-loop",
            "0",
            str(OUT / f"gesturecat-{name}.gif"),
        ],
        stdin=subprocess.PIPE,
    ) as proc:
        for frame in frames:
            proc.stdin.write(frame)
    if proc.returncode:
        raise RuntimeError("Could not encode close-up")


if __name__ == "__main__":
    canvas = Canvas(H)
    sheet(canvas)
    video(canvas)
    closeup("lift-closeup", suspension_frames(canvas))
    closeup("sit-tail", seated_frames(canvas))
