"""Optional legacy MediaPipe -> mouse controller.

Run this file standalone if you want index-finger system mouse control.
The main GestureCat app (gesturecat.py) does not move the system cursor.
"""

import math
import time
from pathlib import Path

import cv2
import mediapipe as mp


MODEL_PATH = Path(__file__).with_name("gesture_recognizer.task")


def clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(value, maximum))


def normalized_to_screen(
    x: float,
    y: float,
    screen_width: int,
    screen_height: int,
) -> tuple[int, int]:
    screen_x = round(clamp(x, 0.0, 1.0) * (screen_width - 1))
    screen_y = round(clamp(y, 0.0, 1.0) * (screen_height - 1))
    return screen_x, screen_y


def is_pinch(landmarks, threshold: float = 0.06) -> bool:
    thumb_tip = landmarks[4]
    index_tip = landmarks[8]
    distance = math.hypot(
        thumb_tip.x - index_tip.x,
        thumb_tip.y - index_tip.y,
    )
    return distance < threshold


def draw_hand_landmarks(frame, landmarks) -> None:
    height, width = frame.shape[:2]
    points = []

    for landmark in landmarks:
        point = (int(landmark.x * width), int(landmark.y * height))
        points.append(point)
        cv2.circle(frame, point, 4, (0, 255, 0), -1)

    connections = (
        (0, 1), (1, 2), (2, 3), (3, 4),
        (0, 5), (5, 6), (6, 7), (7, 8),
        (0, 9), (9, 10), (10, 11), (11, 12),
        (0, 13), (13, 14), (14, 15), (15, 16),
        (0, 17), (17, 18), (18, 19), (19, 20),
        (5, 9), (9, 13), (13, 17),
    )

    for start, end in connections:
        cv2.line(frame, points[start], points[end], (255, 0, 0), 2)


def main() -> None:
    import pyautogui

    if not MODEL_PATH.exists():
        raise FileNotFoundError(f"找不到手势模型：{MODEL_PATH}")

    base_options = mp.tasks.BaseOptions(model_asset_path=str(MODEL_PATH))
    options = mp.tasks.vision.GestureRecognizerOptions(
        base_options=base_options,
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_hands=1,
        min_hand_detection_confidence=0.6,
        min_hand_presence_confidence=0.6,
        min_tracking_confidence=0.6,
    )

    camera = cv2.VideoCapture(0)
    if not camera.isOpened():
        raise RuntimeError("无法打开摄像头，请检查 macOS 摄像头权限。")

    screen_width, screen_height = pyautogui.size()
    pyautogui.PAUSE = 0.0

    smoothing = 0.35
    smooth_x = None
    smooth_y = None
    last_pinch = False
    last_click_time = 0.0
    click_cooldown = 0.5
    frame_index = 0
    previous_time = time.perf_counter()

    try:
        with mp.tasks.vision.GestureRecognizer.create_from_options(options) as recognizer:
            while True:
                success, frame = camera.read()
                if not success:
                    print("读取摄像头画面失败。")
                    break

                frame = cv2.flip(frame, 1)
                rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
                result = recognizer.recognize_for_video(mp_image, frame_index * 33)
                frame_index += 1

                for hand_landmarks in result.hand_landmarks:
                    draw_hand_landmarks(frame, hand_landmarks)

                status = "No hand"
                click_status = ""
                if result.hand_landmarks:
                    hand = result.hand_landmarks[0]
                    target_x, target_y = normalized_to_screen(
                        hand[8].x,
                        hand[8].y,
                        screen_width,
                        screen_height,
                    )

                    if smooth_x is None:
                        smooth_x, smooth_y = target_x, target_y
                    else:
                        smooth_x += smoothing * (target_x - smooth_x)
                        smooth_y += smoothing * (target_y - smooth_y)

                    pyautogui.moveTo(int(smooth_x), int(smooth_y))
                    status = "Pointer ON"

                    pinch_now = is_pinch(hand)
                    now = time.monotonic()
                    if pinch_now and not last_pinch and now - last_click_time >= click_cooldown:
                        pyautogui.click()
                        last_click_time = now
                        click_status = "CLICK"
                    elif pinch_now:
                        click_status = "PINCH"
                    last_pinch = pinch_now
                else:
                    last_pinch = False

                current_time = time.perf_counter()
                fps = 1.0 / max(current_time - previous_time, 1e-6)
                previous_time = current_time

                cv2.putText(frame, f"Hands: {len(result.hand_landmarks)}  FPS: {fps:.1f}",
                            (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
                cv2.putText(frame, f"{status} {click_status}",
                            (20, 75), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 180, 255), 2)
                cv2.putText(frame, "Index finger: move | Pinch: click | Q: quit",
                            (20, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)

                cv2.imshow("GestureCat Controller", frame)
                if cv2.waitKey(1) & 0xFF in (ord("q"), ord("Q")):
                    break
    finally:
        camera.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
