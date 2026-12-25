"""Export the chosen Pixel Drift design as the ImAIg3 app branding."""
from pathlib import Path

from create_logo_concepts import glyph, logo

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'frontend' / 'brand'
OUT.mkdir(parents=True, exist_ok=True)
(OUT / 'imaig3-wordmark.svg').write_text(logo(3, last='3', name='ImAIg3'), encoding='utf-8')

icon = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" role="img" aria-label="ImAIg3">
<title>ImAIg3</title><desc>Pixelated Im on the left and g3 on the right, with smaller peach AI in the center and small surrounding pixels. Selected option 2: larger side text.</desc>
<rect x=".5" y=".5" width="63" height="63" rx="16.5" fill="#282032" stroke="#c4a3f62b"/>
<g transform="translate(2 26.4) scale(0.2)">{glyph('I', 0, 3)}{glyph('m', 48, 3)}</g>
<g transform="translate(43.6 24.8) scale(0.2)">{glyph('g', 0, 3)}{glyph('3', 48, 3)}</g>
<g transform="translate(24.44 23.04) scale(0.21 0.32)" fill="#f8b39b"><path fill-rule="evenodd" d="M0 56 20 0H32L52 56H39L35 44H17L13 56ZM21 33H31L26 17Z"/><rect x="61" width="11" height="56" rx="1.5"/></g>
<g fill="#c4a3f6"><rect x="10" y="12" width="2.5" height="2.5"/><rect x="16" y="49" width="2" height="2"/></g>
<g fill="#9adbc0"><rect x="52" y="12" width="2.5" height="2.5"/><rect x="46" y="50" width="2.5" height="2.5"/></g>
<rect x="31" y="55" width="2" height="2" fill="#f8b39b"/>
</svg>'''
(OUT / 'imaig3-icon.svg').write_text(icon, encoding='utf-8')
(ROOT / 'frontend' / 'favicon.svg').write_text(icon, encoding='utf-8')
print('Exported ImAIg3 wordmark, app icon, and favicon.')
