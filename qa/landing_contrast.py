"""Selected static landing page contrast pairs (not full WCAG certification)."""
from pathlib import Path
pairs=[('Main text', '#23332f', '#ffffff', 4.5), ('Secondary text', '#52625c', '#ffffff', 4.5), ('Secondary on page', '#52625c', '#f6f7f2', 4.5), ('Primary button', '#ffffff', '#376b59', 4.5), ('Primary hover', '#ffffff', '#285444', 4.5), ('Control border', '#64776c', '#ffffff', 3), ('Placeholder', '#64776c', '#ffffff', 4.5), ('Focus', '#285e91', '#ffffff', 3), ('Success', '#286449', '#e5f3eb', 4.5), ('Warning', '#874a25', '#fbeddb', 4.5), ('Error', '#913e3c', '#f9e6e2', 4.5), ('Info', '#3e617e', '#e6eef5', 4.5), ('Neutral', '#45564e', '#e9eee8', 4.5), ('Lavender icon', '#285444', '#e5efe6', 3), ('Hero title', '#23332f', '#fbfaf6', 4.5), ('Hero accent', '#376b59', '#fbfaf6', 4.5), ('Hero accent on lilac', '#376b59', '#e5efe6', 4.5), ('Hero body', '#52625c', '#fbfaf6', 4.5), ('Preview text', '#52625c', '#e8efe6', 4.5), ('Workflow body', '#52625c', '#fdfcf8', 4.5), ('CTA heading', '#23332f', '#e5efe6', 4.5), ('CTA body', '#52625c', '#f9ede1', 4.5), ('CTA kicker', '#285444', '#e5efe6', 4.5), ('Mini nav', '#52625c', '#fdfcf8', 4.5), ('Active mini nav', '#285444', '#e5efe6', 4.5)]
def lum(x):
 v=[int(x[i:i+2],16)/255 for i in (1,3,5)];v=[c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4 for c in v];return sum(a*b for a,b in zip(v,[.2126,.7152,.0722]))
lines=['# Landing page — selected static contrast pairs','','Not full WCAG 2.2 AA certification.','', '| Pair | Foreground | Background | Ratio | Target | Result |','|---|---|---|---:|---:|---|']
for name,fg,bg,minimum in pairs:
 a,b=sorted([lum(fg),lum(bg)]);ratio=(b+.05)/(a+.05);assert ratio>=minimum,(name,ratio);lines.append(f'| {name} | {fg} | {bg} | {ratio:.2f}:1 | {minimum}:1 | PASS |')
print(f'{len(pairs)}/{len(pairs)} static contrast pairs PASS')
(Path(__file__).resolve().parents[1]/'docs/LANDING_CONTRAST_AUDIT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
