"""Build preview-only vector wordmarks. Does not replace the studio branding."""
from pathlib import Path
from html import escape

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'frontend' / 'logo-concepts'
OUT.mkdir(parents=True, exist_ok=True)

GLYPHS = {
    'I': ['11111', '00100', '00100', '00100', '00100', '00100', '11111'],
    'm': ['0000000', '0000000', '1110110', '1001001', '1001001', '1001001', '1001001'],
    'g': ['00000', '00000', '01111', '10001', '10001', '10001', '01111', '00001', '01110'],
    'e': ['00000', '00000', '01110', '10001', '11111', '10000', '01111'],
    '3': ['11110', '00001', '00001', '01110', '00001', '00001', '11110'],
}


def glyph(letter, x, variant):
    rows = GLYPHS[letter]
    occupied = {(c, r) for r, line in enumerate(rows) for c, v in enumerate(line) if v == '1'}
    pieces = []
    for c, r in sorted(occupied):
        gap = 1.45 if variant == 2 else 0
        color = '#c4a3f6'
        if variant == 2:
            color = ['#c4a3f6', '#aa83da', '#df94bd', '#d8b9f8'][(c + r * 3) % 4]
        if variant == 3:
            color = '#c4a3f6' if letter in 'Im' else '#9adbc0'
        opacity = '.18' if variant == 4 else '1'
        rendering = ' shape-rendering="crispEdges"' if variant != 4 else ''
        pieces.append(f'<rect x="{x+c*8+gap/2:g}" y="{r*8+gap/2:g}" width="{8-gap:g}" height="{8-gap:g}" fill="{color}" opacity="{opacity}"{rendering}/>')
    if variant == 4:
        edges = []
        for c, r in occupied:
            xx, yy = x + c * 8, r * 8
            for neighbor, a, b in [((c, r-1), (xx, yy), (xx+8, yy)),
                                    ((c+1, r), (xx+8, yy), (xx+8, yy+8)),
                                    ((c, r+1), (xx+8, yy+8), (xx, yy+8)),
                                    ((c-1, r), (xx, yy+8), (xx, yy))]:
                if neighbor not in occupied:
                    edges.append(f'M{a[0]} {a[1]}H{b[0]}' if a[1] == b[1] else f'M{a[0]} {a[1]}V{b[1]}')
        pieces.append(f'<path d="{" ".join(edges)}" fill="none" stroke="#c4a3f6" stroke-width="1.6" stroke-linejoin="miter"/>')
    return ''.join(pieces)


def logo(variant, last='e', name='ImAIge'):
    shapes = glyph('I', 12, variant) + glyph('m', 60, variant)
    # A and I use continuous contours, contrasting with the square outer glyphs.
    gradient = ('#c4a3f6', '#f8b39b') if variant in (1, 4) else (('#f8b39b', '#df94bd') if variant == 2 else ('#f8b39b', '#f8b39b'))
    shapes += '<g transform="translate(130 0)" fill="url(#ai)"><path fill-rule="evenodd" d="M0 56 20 0H32L52 56H39L35 44H17L13 56ZM21 33H31L26 17Z"/><rect x="61" width="11" height="56" rx="1.5"/></g>'
    shapes += glyph('g', 216, variant) + glyph(last, 264, variant)
    if variant == 3:
        shapes += '<g fill="#c4a3f6"><rect x="0" y="4" width="5" height="5"/><rect x="3" y="28" width="3" height="3"/></g><g fill="#9adbc0"><rect x="313" y="27" width="5" height="5"/><rect x="311" y="46" width="3" height="3"/><rect x="320" y="12" width="3" height="3"/></g>'
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="-4 -8 336 88" role="img" aria-label="{escape(name)}" >
<title>{escape(name)} — {'Pixel Drift' if name != 'ImAIge' else f'logo option {variant}'}</title>
<defs><linearGradient id="ai" x1="0" y1="0" x2="1" y2="1" gradientUnits="objectBoundingBox"><stop stop-color="{gradient[0]}"/><stop offset="1" stop-color="{gradient[1]}"/></linearGradient></defs>
{shapes}</svg>'''


if __name__ == '__main__':
    options = [
        ('Pixel Classic', 'Solid pixel letters + a smooth gradient AI.', 'Cleanest at small sizes. Recommended.'),
        ('Mosaic', 'Individual lilac and rose tiles + a peach AI.', 'A playful, digital-art direction.'),
        ('Pixel Drift', 'Lavender and mint pixels + a warm peach AI.', 'A few escaping pixels add movement.'),
        ('Pixel Outline', 'Outlined pixel letters + a bold gradient AI.', 'A lighter, technical direction.'),
    ]
    cards = []
    for i, (title, description, note) in enumerate(options, 1):
        filename = f'imaige-option-{i:02}.svg'
        (OUT / filename).write_text(logo(i), encoding='utf-8')
        cards.append(f'''<article>
        <div class="card-top"><span class="number">0{i}</span><h2>{escape(title)}</h2>{'<span class="recommended">RECOMMENDED</span>' if i == 1 else ''}</div>
        <div class="hero-logo"><img src="{filename}" alt="ImAIge logo option {i}: {escape(title)}"></div>
        <p>{escape(description)}<br><span>{escape(note)}</span></p>
        <div class="small-label">AT APP HEADER SIZE</div>
        <div class="header-preview"><img src="{filename}" alt="Option {i} at header size"><span class="studio">STUDIO</span><span class="status"><i></i>LOCAL</span></div>
        <a class="download" href="{filename}" download>Download SVG <span>↗</span></a>
        </article>''')

    html = '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ImAIge — Logo directions</title><style>
    *{box-sizing:border-box}body{margin:0;background:#171420;color:#eee8f5;font-family:'Segoe UI',sans-serif}main{max-width:1328px;margin:0 auto;padding:42px 44px 32px}header{display:flex;align-items:end;justify-content:space-between;margin-bottom:28px}.eyebrow{font-size:10px;letter-spacing:2.5px;color:#c4a3f6}h1{font-size:34px;font-weight:560;letter-spacing:-1.2px;margin:10px 0 8px}header p{font-size:13px;line-height:1.65;color:#a69ab8;margin:0}.preview-tag{border:1px solid #574365;border-radius:30px;padding:9px 14px;font-size:10px;letter-spacing:1.2px;color:#c8b4dc;white-space:nowrap}.grid{display:grid;grid-template-columns:1fr 1fr;gap:20px}article{position:relative;border:1px solid #4a3b58;border-radius:17px;padding:22px 25px 18px;background:linear-gradient(140deg,#292232,#201a2a);overflow:hidden}.card-top{display:flex;align-items:center;gap:11px}.number{width:31px;height:31px;display:grid;place-items:center;border-radius:9px;background:#c4a3f615;color:#c4a3f6;font-size:12px;font-weight:600}h2{font-size:16px;font-weight:540;margin:0;letter-spacing:-.2px}.recommended{margin-left:auto;color:#9adbc0;font-size:8px;letter-spacing:1px}.hero-logo{height:139px;display:flex;align-items:center;justify-content:center}.hero-logo img{width:92%;max-width:405px;height:auto}article p{font-size:12px;line-height:1.65;color:#e2d6ed;margin:0 0 17px}article p span{color:#9c8daa}.small-label{font-size:8px;letter-spacing:1.5px;color:#9d8bac;margin-bottom:8px}.header-preview{height:52px;border:1px solid #45354f;background:#171420;border-radius:9px;padding:0 13px;display:flex;gap:9px;align-items:center}.header-preview img{width:112px;height:auto;display:block}.studio{font-size:7px;letter-spacing:2px;color:#9f8eae}.status{margin-left:auto;display:flex;align-items:center;gap:6px;color:#9787a3;font-size:7px;letter-spacing:1.3px}.status i{width:4px;height:4px;border-radius:50%;background:#9adbc0}.download{display:flex;justify-content:space-between;margin-top:13px;color:#ac96bc;text-decoration:none;font-size:10px}.download:hover{color:#e0b7f7}footer{font-size:10px;line-height:1.6;color:#8f7d9f;display:flex;justify-content:space-between;margin-top:22px}footer span:last-child{color:#c4a3f6}@media(max-width:740px){main{padding:28px 20px}.grid{grid-template-columns:1fr}header{align-items:start;gap:20px}.preview-tag{display:none}h1{font-size:29px}.hero-logo{height:135px}footer{gap:20px}.recommended{font-size:7px}}
    </style></head><body><main><header><div><div class="eyebrow">IM AIGE / IDENTITY EXPLORATION</div><h1>A little pixel. A little imagination.</h1><p>Pixelated “Im” and “ge”. A smooth “AI” at the centre.<br>Four wordmarks for your local image studio.</p></div><span class="preview-tag">LOGO CONCEPTS / 01—04</span></header><section class="grid">'''+''.join(cards)+'''</section><footer><span>Vector artwork · transparent SVGs · preview concepts</span><span>Choose a number to develop further.</span></footer></main></body></html>'''
    (OUT / 'index.html').write_text(html, encoding='utf-8')
    print(OUT)
