"""Optional camera input for the pet. Never sends system mouse events."""

from queue import SimpleQueue
from threading import Event, Thread
from time import monotonic


class Finger:
    def __init__(self):
        self.point = None
        self.armed = False
        self.closed = False

    def update(self, hand):
        if not hand:
            self.point = None
            self.armed = False
            # Retain the last physical pinch during brief occlusion. New pickups
            # still require a fresh open-hand sample after tracking returns.
            return None, False

        from gesture_controller import is_pinch

        x, y = hand[8].x, hand[8].y
        if self.point:
            x = self.point[0] * 0.65 + x * 0.35
            y = self.point[1] * 0.65 + y * 0.35
        self.point = x, y
        # Require an open hand before every new pinch, including after tracking loss.
        pressed = is_pinch(hand)
        click = self.armed and pressed
        if pressed:
            self.armed = False
            self.closed = True
        elif not is_pinch(hand, 0.085):
            self.armed = True
            self.closed = False
        return self.point, click

    def sample(self, hand, timestamp):
        point, click = self.update(hand)
        return point, click, self.closed, timestamp


class Camera(Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.stop_requested = Event()
        self.events = SimpleQueue()
        self.error = None

    def run(self):
        camera = None
        try:
            import cv2
            import mediapipe as mp

            from gesture_controller import MODEL_PATH

            options = mp.tasks.vision.GestureRecognizerOptions(
                base_options=mp.tasks.BaseOptions(model_asset_path=str(MODEL_PATH)),
                running_mode=mp.tasks.vision.RunningMode.VIDEO,
                num_hands=1,
            )
            finger = Finger()
            stamp = -1
            with mp.tasks.vision.GestureRecognizer.create_from_options(options) as model:
                if self.stop_requested.is_set():
                    return
                camera = cv2.VideoCapture(0)
                if not camera.isOpened():
                    raise RuntimeError("无法打开摄像头，请检查摄像头权限")
                while not self.stop_requested.is_set():
                    ok, frame = camera.read()
                    if not ok:
                        raise RuntimeError("摄像头读取失败")
                    rgb = cv2.cvtColor(cv2.flip(frame, 1), cv2.COLOR_BGR2RGB)
                    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                    stamp = max(stamp + 1, int(monotonic() * 1000))
                    hands = model.recognize_for_video(image, stamp).hand_landmarks
                    self.events.put(finger.sample(hands[0] if hands else None, monotonic()))
        except Exception as exc:  # noqa: BLE001 - report camera thread errors through the menu
            self.error = str(exc)
        finally:
            if camera is not None:
                camera.release()
