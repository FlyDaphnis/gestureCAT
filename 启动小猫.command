#!/bin/zsh
cd -- "${0:A:h}" || exit 1
exec ../mediapipe-env/bin/python -B gesturecat.py
