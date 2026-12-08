"""Conversion entre les valeurs SuperSource (ATEM) et l'aperçu graphique.

IMPORTANT — APERÇU APPROXIMATIF
-------------------------------
Les fichiers fournis ne documentent ni les unités ni les limites des champs
``x``, ``y``, ``size`` et ``crop_*``. Ce module utilise le modèle usuel des
mélangeurs ATEM, NON VÉRIFIÉ sur votre installation :

* le cadre 16:9 mesure 32 unités de large (x de -16 à +16) et 18 unités de
  haut (y de -9 à +9) ; l'origine (0, 0) est au centre ; y positif = haut ;
* une box de ``size`` 1 couvre tout le cadre ; sa taille est 32*size x 18*size ;
  (x, y) est le centre de la box ;
* les crops sont exprimés dans les unités de la source pleine taille
  (haut/bas : 0 à 18, gauche/droite : 0 à 32), puis mis à l'échelle par size.

Cohérent avec phase_1.json (box 1 en x=16 : moitié droite de l'écran), mais à
confirmer. Les valeurs numériques saisies sont TOUJOURS enregistrées telles
quelles : l'aperçu n'altère jamais les données.

Toute la logique de conversion est ici afin de pouvoir la corriger en un seul
endroit si les mesures réelles diffèrent.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

FRAME_WIDTH_UNITS = 32.0
FRAME_HEIGHT_UNITS = 18.0
HALF_W = FRAME_WIDTH_UNITS / 2
HALF_H = FRAME_HEIGHT_UNITS / 2

# Plages usuelles ATEM (non vérifiées) : servent aux avertissements.
USUAL_X_RANGE = (-48.0, 48.0)
USUAL_Y_RANGE = (-27.0, 27.0)
USUAL_SIZE_RANGE = (0.07, 1.0)
USUAL_CROP_TB_MAX = 18.0
USUAL_CROP_LR_MAX = 32.0

# Plages des champs d'édition (larges, pour ne jamais tronquer une valeur).
EDIT_X_RANGE = (-100.0, 100.0)
EDIT_Y_RANGE = (-100.0, 100.0)
EDIT_SIZE_RANGE = (0.0, 4.0)
EDIT_CROP_MAX = 100.0

DECIMALS = 2


@dataclass(frozen=True)
class Rect:
    left: float
    top: float
    width: float
    height: float

    @property
    def right(self) -> float:
        return self.left + self.width

    @property
    def bottom(self) -> float:
        return self.top + self.height


def _num(value, default: float = 0.0) -> float:
    if isinstance(value, bool):
        return default
    if isinstance(value, (int, float)) and math.isfinite(value):
        return float(value)
    try:
        f = float(value)
        return f if math.isfinite(f) else default
    except (TypeError, ValueError):
        return default


def round_value(value: float) -> float | int:
    """Arrondi à 2 décimales ; 16.0 devient 16 (format du fichier de référence)."""
    v = round(float(value), DECIMALS)
    if v == 0:
        v = 0.0
    return int(v) if v.is_integer() else v


class Mapper:
    """Convertit unités ATEM <-> pixels pour un canevas de taille donnée."""

    def __init__(self, canvas_width: float, canvas_height: float):
        self.w = float(canvas_width)
        self.h = float(canvas_height)

    @property
    def px_per_unit(self) -> float:
        return self.w / FRAME_WIDTH_UNITS

    # --- positions -----------------------------------------------------------
    def unit_to_px(self, x: float, y: float) -> tuple[float, float]:
        px = (x + HALF_W) / FRAME_WIDTH_UNITS * self.w
        py = (HALF_H - y) / FRAME_HEIGHT_UNITS * self.h
        return px, py

    def px_to_unit(self, px: float, py: float) -> tuple[float, float]:
        x = px / self.w * FRAME_WIDTH_UNITS - HALF_W
        y = HALF_H - py / self.h * FRAME_HEIGHT_UNITS
        return x, y

    # --- boxes -----------------------------------------------------------------
    def box_rect(self, x, y, size) -> Rect:
        """Rectangle (pixels) de la box entière, sans crop."""
        s = _num(size, 1.0)
        cx, cy = self.unit_to_px(_num(x), _num(y))
        w = self.w * s
        h = self.h * s
        return Rect(cx - w / 2, cy - h / 2, w, h)

    def visible_rect(self, x, y, size, crop_enable, top, bottom, left, right) -> Rect:
        """Rectangle (pixels) réellement visible après crop."""
        r = self.box_rect(x, y, size)
        if not crop_enable:
            return r
        s = _num(size, 1.0)
        unit = self.px_per_unit * s
        ct, cb = _num(top) * unit, _num(bottom) * unit
        cl, cr = _num(left) * unit, _num(right) * unit
        w = max(0.0, r.width - cl - cr)
        h = max(0.0, r.height - ct - cb)
        return Rect(r.left + cl, r.top + ct, w, h)

    def position_from_rect_center(self, cx_px: float, cy_px: float) -> tuple[float, float]:
        x, y = self.px_to_unit(cx_px, cy_px)
        return round_value(x), round_value(y)

    def size_from_width(self, width_px: float) -> float | int:
        return round_value(max(0.01, width_px / self.w))


def snap(value: float, step: float) -> float:
    if step <= 0:
        return value
    return round(value / step) * step
