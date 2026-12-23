"""Side-by-side preview rendered by the live desktop rig, without the camera."""

import subprocess
from pathlib import Path

import objc
import Quartz as Q

from cat_coats import COATS
from cat_drawing import Canvas
from cat_model import SIZE, WIDTH, Cat
from cat_motion import ease
from preview_lift import INK, TEAL, dot, finish, line, rect, surface, text

OUT = Path(__file__).with_name("docs")
W, H = 296, 146
FPS = 24
SKY = (0.863, 0.922, 0.949)
MINT = (0.842, 0.928, 0.890)
GROUND = (0.55, 0.685, 0.686)


def frames(scale):
    cat = Cat(0, 0, right=True, roaming=False)
    canvases = {key: Canvas(coat=key) for key in COATS}
    dt = 1 / FPS
    for i in range(FPS * 8):
        with objc.autorelease_pool():
            t = i * dt
            if i == FPS * 2:
                cat.act("walk")
            if i == FPS * 4:
                cat.last_walk_phase = cat.phase
                cat.act("sit")
            if cat.state == "walk":
                cat.phase = (t - 2) * 0.75 % 1
            point = None
            if 0.12 <= t < 1.67:
                point = (101, 36)
            if 4.72 <= t < 7.68:
                point = (95, 58)
            cat.look_at(point or (800, 700), dt)
            cat.greeting.update(cat, point, dt, finger=True)
            cat.elapsed += dt
            ctx = surface(W, H, scale)
            for j, (key, canvas) in enumerate(canvases.items()):
                col = j * W / 2
                rect(ctx, col, 0, W / 2, H, SKY if not j else MINT)
                x, y = col + 14, 20
                line(ctx, (col + 16, y + 4.5), (col + 132, y + 4.5), GROUND, 0.5)
                if cat.state == "walk":
                    # Passing floor marks move at exactly the planted paw speed.
                    opacity = ease((t - 2) / 0.26) * (1 - ease((t - 3.74) / 0.26))
                    for n in range(5):
                        px = col + 16 + (n * 23 - (t - 2) * 54) % 115
                        rect(ctx, px, y + 1, 3 * opacity, 0.9, GROUND)
                Q.CGContextDrawImage(ctx, ((x, y), (WIDTH, SIZE)), canvas.render(cat))
                if point:
                    r = cat.greeting.marker_radius
                    dot(ctx, x + point[0], y + point[1], r, (1, 1, 1))
                    dot(ctx, x + point[0], y + point[1], r - 2, (1, 0.18, 0.37))
                text(COATS[key], col + (52 if not j else 46), 118, 11, INK if not j else TEAL, True)
                text(
                    "01   /   BLACK" if not j else "02   /   TUXEDO",
                    col + 51 if not j else col + 49,
                    7,
                    6.5,
                    TEAL,
                    True,
                )
            yield finish(ctx)


def main():
    scale = 4
    base = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgba",
        "-s",
        f"{W * scale}x{H * scale}",
        "-r",
        str(FPS),
        "-i",
        "-",
    ]
    filters = "scale=888:438:flags=area,split[a][b];[a]palettegen[p];[b][p]paletteuse=dither=none"
    with subprocess.Popen(
        base + ["-filter_complex", filters, "-loop", "0", str(OUT / "gesturecat-tuxedo.gif")],
        stdin=subprocess.PIPE,
    ) as proc:
        for i, frame in enumerate(frames(scale)):
            if i == 0:
                subprocess.run(
                    base + ["-frames:v", "1", str(OUT / "gesturecat-coats.png")], input=frame, check=True
                )
            proc.stdin.write(frame)
    if proc.returncode:
        raise RuntimeError("Could not encode coat preview")


if __name__ == "__main__":
    main()
