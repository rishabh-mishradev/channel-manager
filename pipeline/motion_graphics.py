"""Motion-graphics overlays (31 Dec 2026, permanent upgrade).

Har short reel aur song video ke final output par ek jaisa motion
layer: opening accent wipe, bottom progress bar, halka vignette aur
0.35s fade-in. Channel ke hisaab se accent rang badalta hai.
Expressions sirf ffmpeg ke standard drawbox/vignette/fade use karti
hain (real render test se verify).
"""
ACCENTS = {
    "snap": "0xFFD166",
    "snapbakchod": "0xFFD166",
    "ramtech": "0x4DA3FF",
    "ramtechlabs": "0x4DA3FF",
    "editing": "0xB388FF",
    "framewala": "0xB388FF",
}


def accent_for(channel):
    """Channel/naam se accent rang; anjaan par default gold."""
    key = str(channel or "").strip().lower()
    for name, color in ACCENTS.items():
        if name in key:
            return color
    return "0xFFD166"


def final_overlay_chain(total, w, h, accent=None):
    """Final video stream ke liye motion-graphics filter chain.

    total: video ki kul lambai second mein (progress bar isi se badhta
    hai). Invalid/zero par khaali string — caller chain skip kar de.
    """
    if isinstance(total, bool) or not isinstance(total, (int, float)) \
            or total <= 0:
        return ""
    t_total = max(float(total), 0.5)
    col = accent or "0xFFD166"
    return ",".join([
        # Opening kinetic wipe: upar patli accent line 0.6s mein
        # kheench kar aati hai, phir hat jati hai.
        (f"drawbox=x=0:y=0:w='iw*min(1,t/0.6)':h=8:"
         f"color={col}@0.95:t=fill:enable='lt(t,0.6)'"),
        # Bottom progress bar: poori video mein badhta hai.
        (f"drawbox=x=0:y=ih-10:w='iw*min(1,t/{t_total:.2f})':h=10:"
         f"color={col}@0.85:t=fill"),
        # Filmic vignette (kinare halke gehre) + opening fade.
        "vignette=PI/4.8",
        "fade=t=in:st=0:d=0.35",
    ])
