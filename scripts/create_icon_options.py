"""Create review-only icon options without changing the installed app icon."""
from pathlib import Path
from html import escape
import hashlib

from create_logo_concepts import glyph

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'frontend' / 'brand' / 'icon-options'
OUT.mkdir(parents=True, exist_ok=True)
LIVE = [ROOT / 'frontend' / p for p in ['index.html', 'favicon.svg', 'brand/imaig3-icon.svg', 'brand/imaig3-wordmark.svg']]
before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in LIVE}


def initials(x, y, scale, text):
    return f'<g transform="translate({x} {y}) scale({scale})">{glyph(text[0], 0, 3)}{glyph(text[1], 48, 3)}</g>'


def center_ai(sx, sy):
    x, y = 32 - 72 * sx / 2, 32 - 56 * sy / 2
    return f'<g transform="translate({x:g} {y:g}) scale({sx} {sy})" fill="#f8b39b"><path fill-rule="evenodd" d="M0 56 20 0H32L52 56H39L35 44H17L13 56ZM21 33H31L26 17Z"/><rect x="61" width="11" height="56" rx="1.5"/></g>'


def icon(number):
    if number == 1:
        groups = initials(2.5, 26.68, .19, 'Im') + initials(44.4, 25.16, .19, 'g3')
        groups += center_ai(.25, .38)
    elif number == 2:
        groups = initials(2, 26.4, .2, 'Im') + initials(43.6, 24.8, .2, 'g3')
        groups += center_ai(.21, .32)
    else:
        groups = '<rect x="2.5" y="23" width="20.5" height="18" rx="3" fill="#c4a3f612" stroke="#c4a3f647" stroke-width=".5"/><rect x="43" y="23" width="19" height="18" rx="3" fill="#9adbc012" stroke="#9adbc047" stroke-width=".5"/>'
        groups += initials(4.5, 27.52, .16, 'Im') + initials(44.6, 25.52, .18, 'g3')
        groups += center_ai(.22, .43)
    pixels = '<g fill="#c4a3f6"><rect x="10" y="12" width="2.5" height="2.5"/><rect x="16" y="49" width="2" height="2"/></g><g fill="#9adbc0"><rect x="52" y="12" width="2.5" height="2.5"/><rect x="46" y="50" width="2.5" height="2.5"/></g><rect x="31" y="55" width="2" height="2" fill="#f8b39b"/>'
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" role="img" aria-label="ImAIg3 icon option {number}"><title>ImAIg3 — icon option {number}</title><rect x=".5" y=".5" width="63" height="63" rx="16.5" fill="#282032" stroke="#c4a3f62b"/>{groups}{pixels}</svg>'


options = [
    ('Balanced', 'Medium AI with larger side lettering.', 'Keeps AI prominent while giving Im and g3 more room.'),
    ('Larger side text', 'Smaller AI. The largest Im and g3.', 'Best when reading the full name matters most.'),
    ('Separate panels', 'Side lettering in subtle tinted panels.', 'Each part has its own space around a taller AI.'),
]
cards = []
for number, (title, summary, detail) in enumerate(options, 1):
    filename = f'imaig3-icon-option-{number}.svg'
    (OUT / filename).write_text(icon(number), encoding='utf-8')
    cards.append(f'''<article><div class="card-title"><span>{number:02}</span><h2>{escape(title)}</h2></div>
    <div class="large"><img src="{filename}" alt="Option {number}: {escape(title)}"></div>
    <p>{escape(summary)}<small>{escape(detail)}</small></p>
    <div class="actual-label">ACTUAL APP SIZES</div><div class="actual"><div><img width="47" height="47" src="{filename}" alt="Option {number} at 47 pixels"><span>47 px</span></div><div><img width="39" height="39" src="{filename}" alt="Option {number} at 39 pixels"><span>39 px</span></div><div><img width="16" height="16" src="{filename}" alt="Option {number} at 16 pixels"><span>16 px</span></div></div>
    </article>''')

html = '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ImAIg3 — Icon balance options</title><style>
*{box-sizing:border-box}body{margin:0;background:#171420;color:#eee8f5;font-family:'Segoe UI',sans-serif}main{max-width:1240px;padding:36px 32px 30px;margin:auto}.eyebrow{font-size:10px;letter-spacing:2px;color:#c4a3f6}header{display:flex;justify-content:space-between;align-items:center;margin-bottom:25px}h1{font-size:29px;letter-spacing:-.8px;font-weight:550;margin:9px 0}header p{font-size:12px;color:#ab9bb9;margin:0;line-height:1.6}.preview{border:1px solid #574365;border-radius:20px;padding:9px 12px;color:#c4a3f6;font-size:9px;letter-spacing:1px}.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px}article{padding:20px;border:1px solid #4a3b58;border-radius:17px;background:linear-gradient(140deg,#292232,#201a2a)}.card-title{display:flex;gap:10px;align-items:center}.card-title>span{font-size:11px;color:#c4a3f6;border-radius:7px;padding:7px;background:#c4a3f615}h2{font-size:15px;font-weight:550;margin:0}.large{height:228px;display:flex;align-items:center;justify-content:center}.large img{width:192px;height:192px}article p{font-size:11px;line-height:1.6;color:#e3d7ed;min-height:57px;margin:0 0 16px}small{display:block;font-size:10px;color:#9f8cad;margin-top:4px}.actual-label{color:#9885a9;font-size:8px;letter-spacing:1.3px;margin-bottom:10px}.actual{display:flex;justify-content:space-around;align-items:center;gap:20px;padding:15px 8px 12px;border:1px solid #493650;background:#171420;border-radius:10px}.actual>div{display:flex;flex-direction:column;align-items:center;justify-content:end;gap:8px;height:70px}.actual img{display:block}.actual span{font-size:9px;color:#a08bac}footer{display:flex;justify-content:space-between;color:#9f8bad;font-size:10px;margin-top:21px;gap:20px}footer span:last-child{color:#c4a3f6}@media(max-width:800px){.grid{grid-template-columns:1fr}main{max-width:480px;padding:25px 20px}.preview{display:none}h1{font-size:25px}.large{height:215px}.large img{width:184px;height:184px}article p{min-height:0}.actual>div{height:63px}footer{font-size:9px}}
</style></head><body><main><header><div><div class="eyebrow">IMAIG3 / ICON OPTIONS</div><h1>More room for Im and g3.</h1><p>Three proportions with smaller AI and clearer side lettering.<br>Compare the large view and the actual sidebar sizes below.</p></div><span class="preview">PREVIEWS FOR SELECTION</span></header><section class="grid">'''+''.join(cards)+'''</section><footer><span>Lavender Im · Peach AI · Mint g3</span><span>Choose 1, 2, or 3 before applying.</span></footer></main></body></html>'''
(OUT / 'index.html').write_text(html, encoding='utf-8')
assert before == {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in LIVE}, 'A live branding file changed.'
print('Created 3 preview options. Installed app branding is unchanged.')
