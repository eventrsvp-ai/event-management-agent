'use strict';
const menu=document.getElementById('menu'), nav=document.getElementById('navlinks');
function setOpen(open){menu.setAttribute('aria-expanded',String(open));menu.setAttribute('aria-label',open?'Menyunu bağla':'Menyunu aç');nav.classList.toggle('open',open)}
menu.addEventListener('click',()=>setOpen(menu.getAttribute('aria-expanded')!=='true'));
nav.addEventListener('click',e=>{if(e.target.closest('a'))setOpen(false)});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&menu.getAttribute('aria-expanded')==='true'){setOpen(false);menu.focus()}});

const theme=document.getElementById('landing-theme');
function landingTheme(dark){document.documentElement.dataset.theme=dark?'dark':'light';localStorage.setItem('eventrsvp-theme',dark?'dark':'light');theme.innerHTML=`<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="${dark?'M12 3v2 M12 19v2 M3 12h2 M19 12h2 M5.6 5.6l1.4 1.4 M17 17l1.4 1.4 M5.6 18.4L7 17 M17 7l1.4-1.4 M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z':'M20.5 14.1A8.5 8.5 0 0 1 9.9 3.5 8.5 8.5 0 1 0 20.5 14.1z'}"/></svg>`;theme.setAttribute('aria-pressed',String(dark));theme.setAttribute('aria-label',dark?'İşıqlı rejimə keç':'Qaranlıq rejimə keç')}
landingTheme(localStorage.getItem('eventrsvp-theme')==='dark');theme.addEventListener('click',()=>landingTheme(document.documentElement.dataset.theme!=='dark'));
