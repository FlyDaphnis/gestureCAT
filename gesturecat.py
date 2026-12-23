"""Native macOS desktop pet. Launch with ../mediapipe-env/bin/python gesturecat.py."""
import fcntl
import signal
import sys
from math import ceil
from pathlib import Path
from time import monotonic

import AppKit as A
import objc
import Quartz as Q

from cat_coats import COATS, DEFAULT_COAT
from cat_drawing import Canvas, tail_room
from cat_greeting import DWELL
from cat_lift import HOLD, LOSS, Lift, can_lift
from cat_model import HEADROOM, SIZE, WIDTH, Cat, hand_point
from cat_scale import FEET, MAX_SCALE, MIN_SCALE, DisplayScale
from cat_touch import Touch
from cat_wand import Wand
from pet_gestures import Camera
from touch_drawing import PAD, PANEL_SIZE, TouchView, grip_ring
from wand_drawing import TOY_SIZE, draw_anger, draw_frustration, draw_toy

ASSETS = Path(__file__).resolve().parent / "assets"
SCALE_KEY = "GestureCat.DesktopScale"
COAT_KEY = "GestureCat.Coat"
RING_SIZE = 28


def bounds(rect):
    return (*rect.origin, *rect.size)


def panel(width, height):
    win = A.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
        A.NSMakeRect(0, 0, width, height), A.NSWindowStyleMaskNonactivatingPanel,
        A.NSBackingStoreBuffered, False)
    win.setOpaque_(False)
    win.setBackgroundColor_(A.NSColor.clearColor())
    win.setHasShadow_(False)
    win.setHidesOnDeactivate_(False)
    win.setLevel_(A.NSFloatingWindowLevel)
    win.setCollectionBehavior_(A.NSWindowCollectionBehaviorCanJoinAllSpaces |
                               A.NSWindowCollectionBehaviorFullScreenAuxiliary)
    return win


class FingerView(A.NSView):
    radius = 8

    def drawRect_(self, rect):
        r = self.radius - 1
        circle = A.NSBezierPath.bezierPathWithOvalInRect_(A.NSMakeRect(9-r, 9-r, 2*r, 2*r))
        A.NSColor.systemPinkColor().setFill()
        circle.fill()
        A.NSColor.whiteColor().setStroke()
        circle.setLineWidth_(2)
        circle.stroke()


class RingView(A.NSView):
    progress = 0.0

    def drawRect_(self, rect):
        grip_ring(
            A.NSGraphicsContext.currentContext().CGContext(),
            (RING_SIZE / 2, RING_SIZE / 2),
            self.progress,
        )


class FeatherView(A.NSView):
    def drawRect_(self, rect):
        owner = self.owner
        draw_toy(A.NSGraphicsContext.currentContext().CGContext(), (TOY_SIZE/2, TOY_SIZE/2),
                 owner.wand, owner.wand_point, monotonic())


class PetView(A.NSView):
    def acceptsFirstMouse_(self, event):
        return True

    def drawRect_(self, rect):
        cat = self.owner.cat
        ctx = A.NSGraphicsContext.currentContext()
        ctx.saveGraphicsState()
        ctx.setImageInterpolation_(A.NSImageInterpolationNone)
        if cat.mirrored:
            mirror = A.NSAffineTransform.transform()
            mirror.translateXBy_yBy_(WIDTH, 0)
            mirror.scaleXBy_yBy_(-1, 1)
            mirror.concat()
        angry = self.owner.wand.is_angry(cat) or cat.pet_zone == "annoyed"
        canvas = self.owner.tall if cat.lift_pose is not None else self.owner.canvas
        image = canvas.render(cat, angry=angry)
        Q.CGContextDrawImage(ctx.CGContext(), ((0, 0), (WIDTH, canvas.height)), image)
        ctx.restoreGraphicsState()
        if self.owner.wand_on:
            draw_frustration(ctx.CGContext(), cat, self.owner.wand)
        if cat.pet_zone == "annoyed":
            draw_anger(ctx.CGContext(), cat)
        if cat.pet_zone in ("tail", "annoyed"):
            return
        if cat.state == "pet":
            t = cat.elapsed % 1.5
            text = A.NSString.stringWithString_("❤️")
            text.drawAtPoint_withAttributes_((WIDTH/2 - 12, SIZE - 8 + 11*t),
                                            {A.NSFontAttributeName: A.NSFont.systemFontOfSize_(21)})

    def mouseDown_(self, event):
        if self.owner.lift.active:
            return
        self.owner.cat.greeting.clear()
        if event.modifierFlags() & A.NSEventModifierFlagOption:
            self.owner.begin_lift(self.owner.mouse_point(), "mouse", monotonic())
            return
        self.owner.set_wand(False)
        self.owner.touch.clear()
        self.owner.overlay.orderOut_(None)
        if self.owner.cat.state == "jump":
            self.owner.cat.y = self.owner.cat.display_y
            self.owner.cat.act("sit")
        self.owner.grab = self.owner.scale.logical(event.locationInWindow())
        self.owner.dragged = False
        self.owner.update_ring()

    def mouseDragged_(self, event):
        if self.owner.grab:
            self.owner.dragged = True
            x, y = self.owner.mouse_point()
            dx, dy = self.owner.grab
            self.owner.cat.place(x-dx, y-dy, self.owner.area)
            self.owner.redraw()

    def mouseUp_(self, event):
        if self.owner.lift.source=="mouse":
            self.owner.end_lift(monotonic())
            return
        if self.owner.grab is None:
            return
        self.owner.grab = None
        if not self.owner.dragged and event.clickCount() == 1:
            self.owner.tap(self.owner.mouse_point(), fallback=True)

    def rightMouseDown_(self, event):
        self.owner.cat.greeting.clear()
        A.NSMenu.popUpContextMenu_withEvent_forView_(self.owner.menu, event, self)


class DesktopPet(A.NSObject):
    @objc.python_method
    def setup(self, preferences=None):
        self.preferences = preferences if preferences is not None else A.NSUserDefaults.standardUserDefaults()
        self.scale = DisplayScale(self.preferences.doubleForKey_(SCALE_KEY))
        saved = self.preferences.stringForKey_(COAT_KEY)
        self.coat = saved if saved in COATS else DEFAULT_COAT
        # Each coat owns its cached faces and walk frames, including the taller lift panel.
        self.canvases = {
            key: (Canvas(coat=key), Canvas(SIZE + HEADROOM, coat=key)) for key in COATS
        }
        self.canvas, self.tall = self.canvases[self.coat]
        self.lift = Lift()
        self.lift_enabled = True
        self.hint = None
        self.hand_ready = False
        self.sounds = {}
        self.muted = False
        self.grab = None
        self.dragged = False
        self.camera = self.point = None
        self.area = self.scale.bounds(bounds(A.NSScreen.screens()[0].visibleFrame()))
        x, y, width, _ = self.area
        self.cat = Cat(x + (width-WIDTH)/2, y + (18+FEET)/self.scale.value - FEET)
        self.cat.place(self.cat.x, self.cat.y, self.area)
        self.window = panel(WIDTH, SIZE + HEADROOM)
        self.view = PetView.alloc().initWithFrame_(self.window.contentView().bounds())
        self.view.owner = self
        self.window.setContentView_(self.view)
        self.touch = Touch()
        self.regional = True
        self.greeting_enabled = True
        self.debug_touch = False
        self.overlay = panel(*PANEL_SIZE)
        self.overlay.setIgnoresMouseEvents_(True)
        self.overlay.setLevel_(A.NSFloatingWindowLevel + 2)
        overlay_view = TouchView.alloc().initWithFrame_(self.overlay.contentView().bounds())
        overlay_view.owner = self
        self.overlay.setContentView_(overlay_view)
        self.ground = panel(WIDTH, 2)
        self.ground.setIgnoresMouseEvents_(True)
        self.ground.setBackgroundColor_(A.NSColor.colorWithCalibratedRed_green_blue_alpha_(.06,.58,.48,.80))
        self.pointer = panel(18, 18)
        self.pointer.setIgnoresMouseEvents_(True)
        self.pointer.setContentView_(FingerView.alloc().initWithFrame_(self.pointer.contentView().bounds()))
        self.ring = panel(RING_SIZE, RING_SIZE)
        self.ring.setIgnoresMouseEvents_(True)
        self.ring.setLevel_(A.NSFloatingWindowLevel + 1)
        self.ring.setContentView_(RingView.alloc().initWithFrame_(self.ring.contentView().bounds()))
        self.wand = Wand()
        self.wand_on = False
        self.wand_point = None
        self.hand_time = 0
        self.toy = panel(TOY_SIZE, TOY_SIZE)
        self.toy.setIgnoresMouseEvents_(True)
        self.toy.setLevel_(A.NSFloatingWindowLevel + 1)
        feather = FeatherView.alloc().initWithFrame_(self.toy.contentView().bounds())
        feather.owner = self
        self.toy.setContentView_(feather)
        self.menu = A.NSMenu.alloc().initWithTitle_("GestureCat")
        self.menu.setAutoenablesItems_(False)
        self.items = {}
        self.add_size_control()
        self.add_coat_menu()
        self.resize_panels()
        for key, title in [("camera", "开启手势（摄像头）"), ("wand", "逗猫棒（鼠标）"), ("roam", "自由走动"),
                           ("lift", "隔空拎猫"), ("regional", "分区抚摸"), ("greeting", "指尖互动"),
                           ("debug", "显示抚摸区域"),
                           ("watch", "抬头张望"), ("probe", "低头探爪"), ("pounce", "扑小球"),
                           ("jump", "原地跃起"),
                           ("mute", "静音"), ("quit", "退出 GestureCat")]:
            item = self.menu.addItemWithTitle_action_keyEquivalent_(title, "choose:", "")
            item.setTarget_(self)
            item.setRepresentedObject_(key)
            self.items[key] = item
        self.items["roam"].setState_(1)
        self.items["regional"].setState_(1)
        self.items["greeting"].setState_(1)
        self.items["lift"].setState_(1)
        self.status = A.NSStatusBar.systemStatusBar().statusItemWithLength_(A.NSVariableStatusItemLength)
        self.status.button().setTitle_("🐾")
        self.status.button().setToolTip_("GestureCat")
        self.status.setMenu_(self.menu)
        self.last = monotonic()
        self.redraw()
        self.window.orderFrontRegardless()
        self.timer = A.NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            1/30, self, "tick:", None, True)
        A.NSRunLoop.mainRunLoop().addTimer_forMode_(self.timer,A.NSEventTrackingRunLoopMode)

    @objc.python_method
    def mouse_point(self):
        return self.scale.logical(A.NSEvent.mouseLocation())

    @objc.python_method
    def add_size_control(self):
        row = A.NSView.alloc().initWithFrame_(((0, 0), (230, 61)))
        title = A.NSTextField.labelWithString_("小猫大小")
        title.setFrame_(((16, 35), (120, 19)))
        row.addSubview_(title)
        self.scale_label = A.NSTextField.labelWithString_(f"{self.scale.value:.2f}×")
        self.scale_label.setFrame_(((147, 35), (67, 19)))
        self.scale_label.setAlignment_(A.NSTextAlignmentRight)
        self.scale_label.setFont_(
            A.NSFont.monospacedDigitSystemFontOfSize_weight_(13, A.NSFontWeightMedium)
        )
        row.addSubview_(self.scale_label)
        slider = self.slider = A.NSSlider.alloc().initWithFrame_(((13, 7), (204, 25)))
        slider.setMinValue_(MIN_SCALE)
        slider.setMaxValue_(MAX_SCALE)
        slider.setDoubleValue_(self.scale.value)
        slider.setContinuous_(True)
        slider.setAccessibilityLabel_("小猫大小")
        slider.setTarget_(self)
        slider.setAction_("changeSize:")
        row.addSubview_(slider)
        item = self.menu.addItemWithTitle_action_keyEquivalent_("小猫大小", None, "")
        item.setView_(row)
        self.items["scale"] = item
        self.menu.addItem_(A.NSMenuItem.separatorItem())

    @objc.python_method
    def add_coat_menu(self):
        title = "品种 / 毛色"
        root = self.menu.addItemWithTitle_action_keyEquivalent_(title, None, "")
        self.items["coat"] = root
        submenu = A.NSMenu.alloc().initWithTitle_(title)
        submenu.setAutoenablesItems_(False)
        self.coat_items = {}
        for key, label in COATS.items():
            item = submenu.addItemWithTitle_action_keyEquivalent_(label, "changeCoat:", "")
            item.setTarget_(self)
            item.setRepresentedObject_(key)
            item.setState_(int(key == self.coat))
            face = self.canvases[key][0].faces[0]
            item.setImage_(A.NSImage.alloc().initWithCGImage_size_(face, (17, 20)))
            self.coat_items[key] = item
        root.setImage_(self.coat_items[self.coat].image())
        root.setSubmenu_(submenu)
        self.menu.addItem_(A.NSMenuItem.separatorItem())

    def changeCoat_(self, item):
        key = item.representedObject()
        if key == self.coat or key not in self.canvases:
            return
        self.coat_items[self.coat].setState_(0)
        self.coat = key
        self.canvas, self.tall = self.canvases[key]
        self.coat_items[key].setState_(1)
        self.items["coat"].setImage_(item.image())
        self.preferences.setObject_forKey_(key, COAT_KEY)
        self.view.setNeedsDisplay_(True)

    @objc.python_method
    def resize_panels(self):
        # Keep one uniform transform even when AppKit needs integral window sizes.
        for panel, size in (
            (self.window, (WIDTH, SIZE + HEADROOM)),
            (self.overlay, PANEL_SIZE),
            (self.ground, (WIDTH, 2)),
            (self.pointer, (18, 18)),
            (self.ring, (RING_SIZE, RING_SIZE)),
            (self.toy, (TOY_SIZE, TOY_SIZE)),
        ):
            w, h = self.scale.screen(size)
            panel.setContentSize_((ceil(w - 1e-8), ceil(h - 1e-8)))
            view = panel.contentView()
            view.setBoundsSize_(self.scale.logical(view.frame().size))
            view.setNeedsDisplay_(True)

    def changeSize_(self, sender):
        new = DisplayScale(sender.doubleValue())
        old = self.scale
        if self.lift.active or self.grab is not None or new.value == old.value:
            sender.setDoubleValue_(old.value)
            return
        screen = bounds(A.NSScreen.screens()[0].visibleFrame())
        new.reframe(old, self.cat, screen, self.wand)
        self.scale = new
        self.area = new.bounds(screen)
        self.touch.clear()
        self.hint = None
        if self.point is not None:
            self.point = new.logical(old.screen(self.point))
        if self.wand_point is not None:
            self.wand_point = new.logical(old.screen(self.wand_point))
        self.resize_panels()
        if self.point is not None:
            self.position_marker(self.point)
        if self.wand_on and self.wand.lure:
            self.position_toy()
        elif not self.wand_on:
            self.debug_overlay()
        self.redraw()
        self.window.displayIfNeeded()
        sender.setDoubleValue_(new.value)
        self.scale_label.setStringValue_(f"{new.value:.2f}×")
        self.preferences.setDouble_forKey_(new.value, SCALE_KEY)

    @objc.python_method
    def update_ring(self):
        cat = self.cat
        greeting = cat.greeting
        target = None
        progress = 0.0
        if greeting.candidate:
            if not self.debug_touch:
                x, y = greeting.target
                target = (cat.x + cat.facing_x(x), cat.y + y)
                progress = min(1, greeting.dwell / DWELL)
        elif self.lift_enabled and not self.wand_on:
            if self.lift.phase == "pending":
                if not self.debug_touch:
                    target = self.lift.press
                    progress = min(1, self.lift.age / HOLD)
            elif (
                not self.lift.active
                and self.grab is None
                and self.hint is not None
                and can_lift(cat, self.hint)
                and (self.camera or cat.contains(*self.hint) or self.touch.region is not None)
            ):
                target = self.hint
        if target is None:
            if self.ring.isVisible():
                self.ring.orderOut_(None)
            return
        view = self.ring.contentView()
        if view.progress != progress:
            view.progress = progress
            view.setNeedsDisplay_(True)
        x, y = target
        self.ring.setFrameOrigin_(self.scale.screen((x - RING_SIZE / 2, y - RING_SIZE / 2)))
        if not self.ring.isVisible():
            self.ring.orderFrontRegardless()

    @objc.python_method
    def redraw(self):
        # Preserve the grip in screen coordinates as the tail uncoils below the paws.
        y = self.cat.display_y - tail_room(self.cat.lift_pose)
        self.window.setFrameOrigin_(self.scale.origin((self.cat.x, y)))
        self.view.setNeedsDisplay_(True)
        self.update_ring()

    @objc.python_method
    def tap(self, point, fallback=False):
        if self.lift.active or self.cat.pet_zone == "annoyed" or self.cat.walking_away:
            return
        zone = self.touch.tap(self.cat, point) if self.regional else None
        if zone or fallback or self.cat.contains(*point):
            self.react("pet", zone or "head")

    @objc.python_method
    def react(self, action, zone="head"):
        self.set_wand(False)
        if action == "pet":
            self.touch.react(self.cat, zone)
        else:
            self.touch.clear()
            self.cat.act(action)
        self.redraw()
        if zone in ("tail", "annoyed"):
            return
        if not self.muted and action == "pet":
            name = "purr"
            if name not in self.sounds:
                path = ASSETS / "sounds" / (name + ".mp3")
                self.sounds[name] = A.NSSound.alloc().initWithContentsOfFile_byReference_(str(path), True)
            sound = self.sounds[name]
            if sound and not sound.isPlaying():
                sound.setVolume_(.45)
                sound.play()

    @objc.python_method
    def set_wand(self, enabled):
        if not enabled and not self.wand_on:
            return
        self.wand_on = enabled
        self.cat.greeting.clear()
        self.touch = Touch()
        self.overlay.orderOut_(None)
        self.wand_point = None
        self.wand.reset(self.cat)
        self.items["wand"].setState_(int(enabled))
        self.toy.orderOut_(None)
        self.redraw()

    @objc.python_method
    def position_toy(self):
        x, y = self.wand.lure
        self.toy.setFrameOrigin_(self.scale.origin((x-TOY_SIZE/2, y-TOY_SIZE/2)))
        self.toy.contentView().setNeedsDisplay_(True)

    @objc.python_method
    def play_wand(self, dt, mouse):
        if self.camera:
            point = self.point
        else:
            point = tuple(mouse)
        if point and not A.NSPointInRect(self.scale.screen(point), A.NSScreen.screens()[0].frame()):
            point = None
        self.wand_point = point
        self.wand.tick(self.cat, dt, self.area, point)
        if self.wand.finished:
            self.set_wand(False)
            return
        if self.wand.lure:
            self.position_toy()
            if not self.toy.isVisible():
                self.toy.orderFrontRegardless()
        elif self.toy.isVisible():
            self.toy.orderOut_(None)
        self.redraw()

    def choose_(self, item):
        action = item.representedObject()
        if self.lift.active and action not in ("quit","camera","mute","lift"):
            return
        if action == "quit":
            A.NSApplication.sharedApplication().terminate_(None)
        elif action == "lift":
            self.lift_enabled = not self.lift_enabled
            item.setState_(int(self.lift_enabled))
            if not self.lift_enabled:
                self.end_lift(monotonic(),lost=True)
        elif action == "wand":
            self.set_wand(not self.wand_on)
        elif action == "greeting":
            self.greeting_enabled = not self.greeting_enabled
            self.cat.greeting.clear()
            item.setState_(int(self.greeting_enabled))
        elif action == "regional":
            self.regional = not self.regional
            self.touch = Touch()
            item.setState_(int(self.regional))
            if not self.regional:
                self.debug_touch = False
                self.items["debug"].setState_(0)
                self.overlay.orderOut_(None)
        elif action == "debug":
            self.debug_touch = not self.debug_touch
            item.setState_(int(self.debug_touch))
            if self.debug_touch:
                self.regional = True
                self.items["regional"].setState_(1)
                self.set_wand(False)
            else:
                self.overlay.orderOut_(None)
        elif action == "camera":
            self.cat.greeting.clear()
            self.touch.clear()
            self.hand_ready = False
            if self.lift.source == "finger":
                self.end_lift(monotonic(),lost=True)
            if self.camera:
                self.set_wand(False)
                self.camera.stop_requested.set()
                item.setTitle_("正在关闭摄像头…")
                item.setEnabled_(False)
                self.point = None
                self.pointer.orderOut_(None)
            else:
                self.set_wand(self.wand_on)
                self.items["wand"].setTitle_("逗猫棒（食指）")
                self.camera = Camera()
                self.camera.start()
                item.setTitle_("关闭手势")
        elif action == "roam":
            self.cat.roaming = not self.cat.roaming
            item.setState_(int(self.cat.roaming))
        elif action == "mute":
            self.muted = not self.muted
            item.setState_(int(self.muted))
            if self.muted:
                for sound in self.sounds.values():
                    if sound:
                        sound.stop()
        else:
            self.react(action)

    @objc.python_method
    def begin_lift(self,point,source,now):
        if self.wand_on or not self.lift_enabled or self.grab is not None:
            return False
        if not self.lift.begin(self.cat,point,source,now):
            return False
        self.cat.greeting.clear()
        self.touch.clear()
        self.hint=None
        self.lift_menu(False)
        return True

    @objc.python_method
    def lift_menu(self,enabled):
        self.slider.setEnabled_(enabled)
        for key,item in self.items.items():
            if key not in ("quit","camera","lift","mute","coat"):
                item.setEnabled_(enabled)

    @objc.python_method
    def end_lift(self,now,lost=False):
        if not self.lift.active:
            return
        press = self.lift.press
        tap=self.lift.release(now,lost)
        if not self.lift.active:
            self.lift_menu(True)
            if tap and press is not None:
                self.tap(press)

    @objc.python_method
    def position_marker(self, point):
        x, y = point
        self.pointer.setFrameOrigin_(self.scale.screen((x-9,y-9)))

    @objc.python_method
    def handle_hand(self, point, pinch, closed=False, stamp=None):
        self.hand_time = monotonic() if stamp is None else stamp
        self.point = (
            self.scale.logical(hand_point(*point, bounds(A.NSScreen.screens()[0].frame())))
            if point else None
        )
        if self.point is None:
            self.touch.clear()
            self.hand_ready=False
            if self.lift.source=="finger":
                self.lift.move(self.cat,None,self.hand_time)
                if not self.lift.active:
                    self.lift_menu(True)
            self.pointer.orderOut_(None)
            return
        self.position_marker(self.point)
        if not self.pointer.isVisible():
            self.pointer.orderFrontRegardless()
        if self.lift.active:
            if self.lift.source=="finger":
                if closed:
                    self.lift.move(self.cat,self.point,self.hand_time)
                    if not self.lift.active:
                        self.lift_menu(True)
                else:
                    self.end_lift(self.hand_time,lost=self.hand_time-self.lift.last_seen>=LOSS)
            self.hand_ready = not closed
            return
        was_open = self.hand_ready
        self.hand_ready = not closed and not pinch
        if not self.wand_on and self.grab is None and pinch and was_open:
            if self.begin_lift(self.point,"finger",self.hand_time):
                return
            self.tap(self.point)

    @objc.python_method
    def debug_overlay(self):
        if self.debug_touch and self.lift.active:
            self.ground.setFrameOrigin_(self.scale.origin((self.cat.x,self.lift.floor+FEET)))
            if not self.ground.isVisible():
                self.ground.orderFrontRegardless()
        elif self.ground.isVisible():
            self.ground.orderOut_(None)
        if self.debug_touch:
            self.overlay.setFrameOrigin_(self.scale.origin((self.cat.x-PAD[0], self.cat.display_y-PAD[1])))
            self.overlay.contentView().setNeedsDisplay_(True)
            if not self.overlay.isVisible():
                self.overlay.orderFrontRegardless()

    @objc.python_method
    def resize_marker(self):
        marker = self.pointer.contentView()
        size = self.cat.greeting.marker_radius
        if marker.radius != size:
            marker.radius = size
            marker.setNeedsDisplay_(True)

    def tick_(self, timer):
        now = monotonic()
        dt, self.last = min(.1, now - self.last), now
        sampled = False
        if self.camera:
            self.resize_marker()
            if not self.camera.is_alive():
                if self.lift.source=="finger":
                    self.end_lift(now,lost=True)
                item = self.items["camera"]
                item.setEnabled_(True)
                item.setTitle_("开启手势（摄像头）")
                if self.camera.error:
                    print(self.camera.error, file=sys.stderr)
                    item.setTitle_("手势失败，检查相机权限后重试")
                self.camera = None
                self.cat.greeting.clear()
                self.set_wand(False)
                self.items["wand"].setTitle_("逗猫棒（鼠标）")
                self.handle_hand(None, False)
            elif not self.camera.stop_requested.is_set():
                while not self.camera.events.empty():
                    sample=self.camera.events.get()
                    if now-sample[3] < LOSS:
                        self.handle_hand(*sample)
                        sampled = True
                if self.point and now - self.hand_time > .45:
                    self.handle_hand(None, False)
        self.area = self.scale.bounds(bounds(A.NSScreen.screens()[0].visibleFrame()))
        if self.grab is None:
            mouse = self.mouse_point()
            if self.lift.active:
                if self.lift.source=="mouse" and self.lift.phase in ("pending","lift","hang"):
                    if A.NSEvent.pressedMouseButtons() & 1:
                        self.lift.move(self.cat,tuple(mouse),now)
                    else:
                        self.end_lift(now)
                self.lift.tick(self.cat,dt,self.area,now)
                if not self.lift.active:
                    self.lift_menu(True)
                    self.touch.clear()
                self.debug_overlay()
                self.redraw()
                return
            if self.ground.isVisible():
                self.ground.orderOut_(None)
            self.hint = self.point if self.camera else tuple(mouse)
            if self.wand_on:
                self.play_wand(dt, mouse)
                return
            self.cat.look_at(self.point or mouse, dt)
            if self.regional:
                point = self.point if self.camera else tuple(mouse)
                region = self.touch.update(self.cat, point, dt, finger=bool(self.camera))
                if self.camera and self.touch.point:
                    self.hint = self.touch.point
                    self.position_marker(self.touch.point)
                if region:
                    self.react("pet", region)
            if self.greeting_enabled:
                if self.camera:
                    valid = self.hand_ready and now - self.hand_time < LOSS
                else:
                    valid = not A.NSEvent.pressedMouseButtons()
                self.cat.greeting.update(
                    self.cat, self.hint if valid else None, dt,
                    finger=bool(self.camera), sampled=sampled or not self.camera,
                )
            hover = self.cat.contains(*mouse) or (
                self.point is not None and self.cat.contains(*self.point)) or self.touch.region is not None
            pos = tuple(self.window.frame().origin)
            self.cat.tick(dt, self.area, hover)
            self.debug_overlay()
            if pos != self.scale.origin((self.cat.x, self.cat.display_y)):
                self.redraw()
            else:
                self.update_ring()
                self.view.setNeedsDisplay_(True)

    def applicationWillTerminate_(self, notification):
        if self.camera:
            self.camera.stop_requested.set()
            self.camera.join(timeout=2)


def main():
    # Avoid a second menu item and competing camera threads on repeated launches.
    with open(__file__, "rb") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("GestureCat 已在运行，请查看菜单栏 🐾")
            return
        app = A.NSApplication.sharedApplication()
        app.setActivationPolicy_(A.NSApplicationActivationPolicyAccessory)
        pet = DesktopPet.alloc().init()
        app.setDelegate_(pet)
        pet.setup()
        signal.signal(signal.SIGINT, lambda *_: app.terminate_(None))
        app.run()


if __name__ == "__main__":
    main()
