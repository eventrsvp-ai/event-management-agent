"""Static WCAG contrast checks for Harmony theme tokens; not a full accessibility audit."""
from pathlib import Path

def lum(h):
    rgb=[int(h[i:i+2],16)/255 for i in (1,3,5)]
    return sum(w*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4) for w,v in zip((.2126,.7152,.0722),rgb))

themes={
'Light':dict(text='#252b3a',muted='#566176',surface='#fcfcfe',page='#f4f5f8',subtle='#f0f2f8',hero='#e9edf7',accent='#515f9c',link='#414d86',button='#ffffff',hover='#414d86',control='#758097',focus='#4556a1',selected='#e7ebf7',semantic=[('#286347','#e5f2eb'),('#963f53','#f7e7ec'),('#80531f','#f7eddd'),('#385e91','#e5edf8'),('#505d72','#e9ecf2')]),
'Dark':dict(text='#e3e7ef',muted='#b4bfd1',surface='#222735',page='#191d27',subtle='#2b3242',hero='#293246',accent='#aab7ee',link='#c0cbfa',button='#212941',hover='#c0cbfa',control='#8290a8',focus='#b8c5ff',selected='#333d58',semantic=[('#aad9c0','#2a4239'),('#f0b5c1','#482e3a'),('#ebcd9a','#463b2d'),('#b1cbef','#2e405a'),('#d3dbea','#353e50')])}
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
lines=['# Harmony Edition contrast audit','Static color pairs in both themes. Not a full WCAG 2.2 AA audit.','','| Pair | Foreground | Background | Ratio | Minimum | Result |','|---|---|---|---:|---:|---|']
failed=[]
for name,fg,bg,minimum in pairs:
    a,b=sorted([lum(fg),lum(bg)]);ratio=(b+.05)/(a+.05);ok=ratio>=minimum
    if not ok:failed.append((name,ratio))
    lines.append(f'| {name} | {fg} | {bg} | {ratio:.2f}:1 | {minimum}:1 | {"PASS" if ok else "FAIL"} |')
Path('docs/HARMONY_CONTRAST_AUDIT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(f'{len(pairs)-len(failed)}/{len(pairs)} contrast pairs passed');print(failed);raise SystemExit(bool(failed))
