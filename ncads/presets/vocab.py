from __future__ import annotations

SPEED_S = {"flash": 0.15, "fast": 0.3, "normal": 0.6, "slow": 1.0, "vslow": 1.8}
SPEED_M = {"flash": ("preset.sp_flash", "éclair"), "fast": ("preset.sp_fast", "rapide"),
           "normal": ("preset.sp_normal", "normal"), "slow": ("preset.sp_slow", "lent"),
           "vslow": ("preset.sp_vslow", "très lent")}
SPEED_F = {"flash": ("preset.sp_flash", "éclair"), "fast": ("preset.sp_fast", "rapide"),
           "normal": ("preset.sp_normal_f", "normale"), "slow": ("preset.sp_slow_f", "lente"),
           "vslow": ("preset.sp_vslow_f", "très lente")}

SHARP_IN, SHARP_OUT = ("Quintic", "EasyOut"), ("Quintic", "EasyIn")
SOFT = ("Sinusoidal", "EasyInOut")
BOUNCE_IN, BOUNCE_OUT = ("Back", "EasyOut"), ("Back", "EasyIn")
ELASTIC_IN, ELASTIC_OUT = ("Elastic", "EasyOut"), ("Elastic", "EasyIn")
LINEAR = ("Linear", "EasyIn")
SINE_IN, SINE_OUT = ("Sinusoidal", "EasyIn"), ("Sinusoidal", "EasyOut")
QUAD_IN, QUAD_OUT = ("Quadratic", "EasyIn"), ("Quadratic", "EasyOut")
STYLE_CURVES = {"sharp": (SHARP_IN, SHARP_OUT), "soft": (SOFT, SOFT), "bounce": (BOUNCE_IN, BOUNCE_OUT),
                "elastic": (ELASTIC_IN, ELASTIC_OUT), "linear": (LINEAR, LINEAR)}
STYLE_M = {"sharp": ("preset.st_sharp", "net"), "soft": ("preset.st_soft", "doux"),
           "bounce": ("preset.st_bounce", "rebond"), "elastic": ("preset.st_elastic", "élastique"),
           "linear": ("preset.st_linear", "linéaire"), "recoil": ("preset.st_recoil", "avec recul")}
STYLE_F = {"sharp": ("preset.st_sharp_f", "nette"), "soft": ("preset.st_soft_f", "douce")}

COLOR_RGBA = {"black": (0.0, 0.0, 0.0, 1.0), "red": (1.0, 0.1, 0.1, 1.0), "orange": (1.0, 0.5, 0.0, 1.0),
              "yellow": (1.0, 0.9, 0.0, 1.0), "green": (0.1, 1.0, 0.2, 1.0), "cyan": (0.0, 1.0, 1.0, 1.0),
              "blue": (0.1, 0.3, 1.0, 1.0), "purple": (0.6, 0.2, 1.0, 1.0), "magenta": (1.0, 0.0, 1.0, 1.0),
              "pink": (1.0, 0.4, 0.7, 1.0)}
COLOR = {"black": ("preset.c_black", "noir"), "red": ("preset.c_red", "rouge"),
         "orange": ("preset.c_orange", "orange"), "yellow": ("preset.c_yellow", "jaune"),
         "green": ("preset.c_green", "vert"), "cyan": ("preset.c_cyan", "cyan"), "blue": ("preset.c_blue", "bleu"),
         "purple": ("preset.c_purple", "violet"), "magenta": ("preset.c_magenta", "magenta"),
         "pink": ("preset.c_pink", "rose")}
COLORS = tuple(COLOR_RGBA)

DIR = {"left": ("dir.left", "la gauche"), "right": ("dir.right", "la droite"), "top": ("dir.top", "le haut"),
       "bottom": ("dir.bottom", "le bas")}
DIRS = tuple(DIR)
OPPOSITE = {"left": "right", "right": "left", "top": "bottom", "bottom": "top"}

AMOUNT_M = {"light": ("preset.am_light", "léger"), "medium": ("preset.am_medium", "moyen"),
            "strong": ("preset.am_strong", "fort"), "moderate": ("preset.am_moderate", "modéré")}
AMOUNT_F = {"light": ("preset.am_light_f", "légère"), "medium": ("preset.am_medium_f", "moyenne"),
            "strong": ("preset.am_strong_f", "forte"), "deep": ("preset.am_deep_f", "profonde")}

TURN = {"cw": ("preset.cw", "sens horaire"), "ccw": ("preset.ccw", "sens antihoraire")}
TURN_SIGN = {"cw": -1.0, "ccw": 1.0}
LEAN_SIGN = {"left": 1.0, "right": -1.0}
LEAN = {"left": ("preset.lean_left", "vers la gauche"), "right": ("preset.lean_right", "vers la droite")}

TEMPO_M = {"slow": ("preset.sp_slow", "lent"), "normal": ("preset.sp_normal", "normal"),
           "fast": ("preset.sp_fast", "rapide")}
TEMPO_F = {"slow": ("preset.sp_slow_f", "lente"), "normal": ("preset.sp_normal_f", "normale"),
           "fast": ("preset.sp_fast", "rapide")}
FREQ = {"rare": ("preset.fq_rare", "espacé"), "often": ("preset.fq_often", "fréquent"),
        "continuous": ("preset.fq_continuous", "continu")}
RUB_MODE = {"smooth": ("preset.rub_smooth", "continu"), "jerky": ("preset.rub_jerky", "saccadé")}
