"""Draws docs/how-it-works.svg (three panels side by side) and how-it-works-mobile.svg (stacked).

  python docs/render_how_it_works.py

The route, prices and alert in the drawing are an example. Without animation support, or with
"reduce motion" switched on, the finished picture is shown.
"""

from pathlib import Path

OUT = Path(__file__).parent
W, H = 272, 330  # one panel
LOOP = 14  # seconds
AMBER, TEXT, DIM, PANEL, LINE = "#ffc83d", "#f6f3ea", "#9aa4b2", "#1a2028", "#303844"
frames: list[str] = []


def show(at: float, move: str = "") -> str:
    """Class for something that appears `at` seconds into the loop and stays until it restarts."""
    name = f"s{len(frames)}"
    a, b, hidden = 100 * at / LOOP, 100 * (at + 0.45) / LOOP, f"opacity:0;{f'transform:{move}' if move else ''}"
    frames.append(f"@keyframes {name}{{0%,{a:.2f}%{{{hidden}}}{b:.2f}%,97%{{opacity:1;transform:none}}"
                  f"100%{{opacity:0}}}}.{name}{{animation:{name} {LOOP}s ease-out infinite}}")
    return name


def draw(at: float, length: float) -> str:
    name = f"s{len(frames)}"
    a, b = 100 * at / LOOP, 100 * (at + 0.9) / LOOP
    frames.append(f"@keyframes {name}{{0%,{a:.2f}%{{stroke-dashoffset:{length}}}{b:.2f}%,100%{{stroke-dashoffset:0}}}}"
                  f".{name}{{stroke-dasharray:{length};animation:{name} {LOOP}s ease-out infinite}}")
    return name


def text(x, y, s, size=13, fill=TEXT, weight=400, anchor="start", cls="") -> str:
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}" '
            f'text-anchor="{anchor}" class="{cls}">{s}</text>')


def panel(title: str, lines: list[str], body: str) -> str:
    notes = "".join(text(18, 286 + 18 * i, s, 12.5, DIM) for i, s in enumerate(lines))
    return (f'<rect width="{W}" height="{H}" rx="12" fill="{PANEL}" stroke="{LINE}"/>'
            f'{text(18, 32, title, 16, TEXT, 600)}{body}{notes}')


def routes() -> str:
    start, end = ["MUC", "PRG", "VIE", "BER", "IST"], ["TYO", "LAX", "SEL", "BKK", "SOF"]
    ys = [72, 112, 152, 192, 232]
    links = [(0, 1), (0, 4), (1, 2), (1, 0), (3, 3), (3, 1), (4, 0), (4, 3), (2, 4)]
    body = ""
    for i, (a, b) in enumerate(links):
        body += (f'<path d="M62 {ys[a]}C120 {ys[a]} 150 {ys[b]} 208 {ys[b]}" fill="none" stroke="#5b6878" '
                 f'stroke-width="1.3" class="{draw(0.3 + 0.16 * i, 230)}"/>')
    path = f"M62 {ys[2]}C120 {ys[2]} 150 {ys[2]} 208 {ys[2]}"
    body += f'<path d="{path}" fill="none" stroke="{AMBER}" stroke-width="2.5" class="{draw(2.2, 150)}"/>'
    for y, a, b in zip(ys, start, end, strict=True):
        hot = y == ys[2]
        for x, s, anchor, dot in ((50, a, "end", 60), (220, b, "start", 210)):
            color = AMBER if hot else TEXT
            body += text(x, y + 4.5, s, 13, color, 600, anchor)
            body += f'<circle cx="{dot}" cy="{y}" r="3.5" fill="{color}"/>'
    return panel("1. Check the prices", ["About 20,000 routes per check,", "plus two flight-deal sites"], body)


def prices() -> str:
    past = [1010, 960, 1045, 990, 1020, 975, 1060, 1000, 985, 1030, 995, 1005]

    def y(p: float) -> float:
        return 92 + (1100 - p) * 0.27

    body = (f'<path d="M18 {y(1000)}H254" stroke="{DIM}" stroke-dasharray="4 4"/>'
            f'{text(18, y(1000) - 26, "Usual price €1,000", 12.5, DIM)}'
            f'<g class="{show(5.2)}"><rect x="18" y="{y(600)}" width="236" height="{250 - y(600)}" fill="{AMBER}" '
            f'opacity=".13"/>{text(26, 246, "40% or more below usual", 12.5, AMBER)}</g>')
    for i, p in enumerate(past):
        body += f'<circle cx="{26 + 16 * i}" cy="{y(p):.1f}" r="4" fill="{TEXT}" class="{show(3.2 + 0.14 * i)}"/>'
    body += (f'<path d="M202 {y(1005):.1f}L234 {y(590):.1f}" stroke="{AMBER}" stroke-width="2" '
             f'class="{draw(5.8, 120)}"/>'
             f'<g class="{show(6.4)}"><circle cx="234" cy="{y(590):.1f}" r="6.5" fill="{AMBER}"/>'
             f'{text(220, y(590) - 10, "€590", 16, AMBER, 700, "end")}</g>')
    notes = ["Median of the route’s own history,", "plus a price cap for each region"]
    return panel("2. Compare with the usual", notes, body)


def message() -> str:
    body = (f'<g class="{show(7.4, "translateY(14px)")}"><rect x="18" y="54" width="236" height="104" rx="12" '
            f'fill="#f6f3ea"/>{text(32, 78, "Price dropped", 13, "#8a5a00", 700)}'
            f'{text(32, 100, "Vienna → Seoul", 15, "#11151b", 700)}'
            f'{text(32, 121, "€590 return, 41% below usual", 13, "#11151b")}'
            f'{text(32, 143, "Check live on Google Flights", 13, "#1d5fa8")}</g>'
            f'{text(18, 178, "Long haul: sent at once", 12.5, AMBER, 400, "start", show(7.8))}'
            f'<g class="{show(9.4, "translateY(14px)")}"><rect x="18" y="194" width="236" height="46" rx="12" '
            f'fill="#2a323d"/>{text(32, 214, "Today’s short-haul fares", 13, TEXT, 600)}'
            f'{text(32, 231, "Prague → Budapest €28, …", 12.5, "#c5ccd6")}</g>'
            f'{text(18, 258, "Short haul: one silent message a day", 12.5, DIM, 400, "start", show(9.8))}')
    return panel("3. Send a Telegram message", ["Each fare once, again only if it", "falls by another 5%"], body)


def svg(width: int, height: int, places: list[tuple[int, int]], panels: list[str]) -> str:
    label = ("How the bot works, with example prices: it checks about 20,000 routes, compares each fare with the "
             "route's usual price, then sends long-haul deals at once and short-haul ones in a daily message.")
    body = "".join(f'<g transform="translate({x} {y})">{p}</g>' for (x, y), p in zip(places, panels, strict=True))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="{label}">'
            f'<style>text{{font-family:-apple-system,"Segoe UI",Helvetica,Arial,sans-serif}}{"".join(frames)}'
            f'@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>'
            f'<rect width="{width}" height="{height}" rx="18" fill="#11151b"/>{body}</svg>\n')


if __name__ == "__main__":
    panels = [routes(), prices(), message()]
    (OUT / "how-it-works.svg").write_text(svg(864, 354, [(12, 12), (296, 12), (580, 12)], panels))
    (OUT / "how-it-works-mobile.svg").write_text(svg(296, 1038, [(12, 12), (12, 354), (12, 696)], panels))
