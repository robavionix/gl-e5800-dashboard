"""GL-Link's look on a 240x320 panel: iOS's dark palette, Inter for SF Pro, Lucide for SF
Symbols (SF Pro and SF Symbols may only be used on Apple's platforms)."""

import json
import os
from functools import lru_cache

from PIL import ImageFont

W, H = 240, 320

# iOS dark appearance (UIColor's dark values), as GL-Link draws in dark mode.
BG = (0, 0, 0)
CARD = (28, 28, 30)            # secondarySystemGroupedBackground
CARD_PRESSED = (44, 44, 46)    # tertiarySystemGroupedBackground
FILL = (58, 58, 60)            # a switch's track off, a meter's empty part
SEPARATOR = (56, 56, 58)
LABEL = (255, 255, 255)
LABEL2 = (152, 152, 159)       # secondaryLabel on black
LABEL3 = (92, 92, 96)          # tertiaryLabel on black

BLUE = (10, 132, 255)          # the accent: GL-Link has no AccentColor of its own
GREEN = (48, 209, 88)
ORANGE = (255, 159, 10)
RED = (255, 69, 58)
YELLOW = (255, 214, 10)
TEAL = (100, 210, 255)
INDIGO = (94, 92, 230)
PURPLE = (191, 90, 242)
PINK = (255, 55, 95)

# Metrics, in panel pixels.
MARGIN = 10
GAP = 8
RADIUS = 12
STATUS_H = 20
TABBAR_H = 38
CONTENT_TOP = STATUS_H
CONTENT_BOTTOM = H - TABBAR_H
ROW_H = 36

HERE = os.path.dirname(__file__)
FONTS = os.path.join(HERE, "fonts")
# GL's own CJK face, already on the router: Inter has no Chinese, Japanese or Korean.
CJK = "/etc/gl_screen/language/ttf/default_cn_medium.ttf"

WEIGHTS = {"regular": "Inter-Regular", "medium": "Inter-Medium",
           "semibold": "Inter-SemiBold", "bold": "Inter-Bold"}


@lru_cache(maxsize=None)
def font(size, weight="medium"):
    return ImageFont.truetype(os.path.join(FONTS, WEIGHTS[weight] + ".ttf"), size)


@lru_cache(maxsize=None)
def cjk_font(size):
    try:
        return ImageFont.truetype(CJK, size)
    except OSError:
        return font(size)


@lru_cache(maxsize=None)
def icon_font(size):
    return ImageFont.truetype(os.path.join(FONTS, "lucide.ttf"), size)


with open(os.path.join(FONTS, "lucide-codepoints.json")) as f:
    ICONS = {k: chr(v) for k, v in json.load(f).items()}

# Type ramp, after the app's: large title, title, value (title3 semibold), body, caption.
LARGE_TITLE = (22, "bold")
TITLE = (17, "semibold")
VALUE = (17, "semibold")
BODY = (13, "medium")
BODY_REGULAR = (13, "regular")
CAPTION = (11, "medium")
SMALL = (10, "semibold")
