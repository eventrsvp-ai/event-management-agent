"""Static WCAG contrast checks for Atelier theme tokens; not a full accessibility audit."""
from pathlib import Path

def lum(h):
    rgb=[int(h[i:i+2],16)/255 for i in (1,3,5)]
    return sum(w*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4) for w,v in zip((.2126,.7152,.0722),rgb))

themes={
'Light':dict(text='#30343b',muted='#5d6470',surface='#fdfcfa',page='#f5f3ef',subtle='#f1efe9',hero='#e8edf3',accent='#596b92',link='#43567e',button='#ffffff',hover='#43567e',control='#7c7e88',focus='#51638d',selected='#e7eaf2',semantic=[('#286347','#e6f0e9'),('#963f53','#f5e9e9'),('#80531f','#f5eddf'),('#385e91','#e6edf4'),('#505d72','#ecebe8')]),
'Dark':dict(text='#e0e4e9',muted='#b9c1cb',surface='#292f37',page='#20252c',subtle='#333a44',hero='#333d4b',accent='#adbfdf',link='#c8d5ec',button='#263343',hover='#c8d5ec',control='#929ba9',focus='#c1d2f1',selected='#3c485c',semantic=[('#aad9c0','#35483e'),('#f0b5c1','#49383e'),('#ebcd9a','#494133'),('#b1cbef','#39485b'),('#d3dbea','#3e4650')])}
pairs=[]
for name,t in themes.items():
    for fg in ('text','muted','link'):
        for bg in ('surface','page','subtle','hero'):
            pairs.append((f'{name} {fg}/{bg}',t[fg],t[bg],4.5))
    for bg in ('surface','subtle','hero'):
        for fg in ('control','focus'):
            pairs.append((f'{name} {fg}/{bg}',t[fg],t[bg],3))
    pairs += [(f'{name} primary',t['button'],t['accent'],4.5),(f'{name} primary hover',t['button'],t['hover'],4.5),(f'{name} active navigation',t['link'],t['selected'],4.5)]
    for i,(fg,bg) in enumerate(t['semantic']):pairs.append((f'{name} status {i+1}',fg,bg,4.5))
    for c in ('#658e7a','#6e91bd','#b77b8b','#9d7d50','#78859b'):pairs.append((f'{name} chart marker {c}',c,t['surface'],3))
lines=['# Atelier Edition contrast audit','Static color pairs in both themes. Not a full WCAG 2.2 AA audit.','','| Pair | Foreground | Background | Ratio | Minimum | Result |','|---|---|---|---:|---:|---|']
failed=[]
for name,fg,bg,minimum in pairs:
    a,b=sorted([lum(fg),lum(bg)]);ratio=(b+.05)/(a+.05);ok=ratio>=minimum
    if not ok:failed.append((name,ratio))
    lines.append(f'| {name} | {fg} | {bg} | {ratio:.2f}:1 | {minimum}:1 | {"PASS" if ok else "FAIL"} |')
Path('docs/ATELIER_CONTRAST_AUDIT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(f'{len(pairs)-len(failed)}/{len(pairs)} contrast pairs passed');print(failed);raise SystemExit(bool(failed))
