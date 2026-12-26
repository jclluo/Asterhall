// Features register the commands their buttons send.
const commands={};
const paths={
 layers:'M2 8 12 3 22 8 12 13ZM2 12 12 17 22 12M2 16 12 21 22 16',house:'M3 10 12 3 21 10V21H15V14H9V21H3Z',workspace:'M3 4H21V20H3ZM9 4V20M9 10H21',cast:'M15 20V18C15 13 3 13 3 18V20M9 11A4 4 0 1 0 9 3 4 4 0 1 0 9 11M16 4Q22 7 16 11M18 14Q22 15 21 20',
 progress:'M12 3A9 9 0 1 0 21 12M12 3V12H21A9 9 0 0 0 12 3ZM5 6L12 12', heart:'M20 5Q16 2 12 7 8 2 4 5 0 9 5 14L12 21 19 14Q24 9 20 5Z',review:'M5 3H19V21L12 16 5 21Z',desktop:'M2 4H22V17H2ZM12 17V21M7 21H17',tablet:'M4 3H20V21H4ZM11 18H13',phone:'M6 2H18V22H6ZM11 19H13',expand:'M3 9V3H9M15 3H21V9M21 15V21H15M9 21H3V15',
 check:'M4 12 9 17 20 6',close:'M5 5 19 19M19 5 5 19',go:'M9 6 15 12 9 18',arrow:'M4 12H20M14 6 20 12 14 18',moon:'M20 15A9 9 0 0 1 9 4 9 9 0 1 0 20 15Z',sun:'M17 12A5 5 0 1 1 7 12 5 5 0 1 1 17 12M12 2V4M12 20V22M2 12H4M20 12H22M5 5L6 6M18 18L19 19M5 19L6 18M18 6L19 5',pause:'M7 5V19M17 5V19',play:'M6 4 20 12 6 20Z',label:'M3 4H21V16H12L6 21V16H3ZM7 10H17',plus:'M5 12H19M12 5V19',minus:'M5 12H19',plug:'M9 2V7M15 2V7M6 7H18V11A6 6 0 0 1 6 11ZM12 17V22',save:'M12 3V16M6 10 12 16 18 10M3 16V21H21V16',copy:'M8 8H21V21H8ZM16 5V3H3V16H5',mic:'M9 6A3 3 0 0 1 15 6V12A3 3 0 0 1 9 12ZM5 11V12A7 7 0 0 0 19 12V11M12 19V22',send:'M12 20V4M5 11 12 4 19 11',message:'M21 12A9 9 0 0 1 8 20L3 21 4 16A9 9 0 1 1 21 12ZM8 10H16M8 14H14',folder:'M2 6H10L12 8H22V20H2Z',search:'M17 10A7 7 0 1 1 3 10A7 7 0 1 1 17 10ZM15 15 21 21',dots:'M4 12H5M11 12H12M18 12H19',pin:'M5 3H19L16 7V11L20 15H4L8 11V7ZM12 15V22',undo:'M8 5 3 10 8 15M3 10H15A5 5 0 0 1 15 20H10',back:'M15 6 9 12 15 18',notes:'M4 3H16L20 7V21H4ZM8 10H16M8 14H16',edit:'M4 16 17 3 21 7 8 20 3 21ZM13 7 17 11',
};
function icon(k){return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[k]}"/></svg>`}
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const btt=(cmd,symbol,label,cls='',inner='')=>`<button type="button" class="${cls}" title="${esc(label)}" aria-label="${esc(label)}" data-cmd="${cmd}">${symbol?icon(symbol):''}${inner}</button>`;
const dot=i=>`<i class="dot" style="--dot:${team[i]?.working?'var(--mint)':'var(--dim)'}"></i>`;
const avatar=(i,full=false,pose='idle')=>`<div style="--t:${team[i].tint}" class="avatar ${full?'full':''}"><canvas width="56" height="${full?60:56}" data-id="${i}" data-pose="${pose}" data-crop="${+!full}" aria-label="${team[i].name}"></canvas></div>`;
Object.assign(paths,{
 clip:'M20 11 11 20a6 6 0 0 1-8.5-8.5L12 2a4.3 4.3 0 0 1 6.1 6.1l-9.5 9.5a2.4 2.4 0 0 1-3.4-3.4l9-9',
 bell:'M6 9a6 6 0 0 1 12 0c0 5 2 6 2 8H4c0-2 2-3 2-8M10 20a2.4 2.4 0 0 0 4 0',
 sidebar:'M3 4H21V20H3ZM9 4V20',pen:'M15 4L19 8M4 20 8 19 21 6 17 2 4 15ZM13 20H21',lock:'M5 10H19V21H5ZM8 10V7A4 4 0 0 1 16 7V10M12 14V16',
 at:'M16 12a4 4 0 1 0-8 0 4 4 0 1 0 8 0M16 8V14C16 18 21 17 21 12A9 9 0 1 0 16 20',
 settings:'M4 5H20M4 12H20M4 19H20M8 3V7M16 10V14M10 17V21',trash:'M4 6H20M9 6V3H15V6M6 6 7 21H17L18 6M10 10V17M14 10V17',hash:'M10 3L6 21M18 3L14 21M4 9H21M3 15H20',down:'M5 9 12 16 19 9',stop:'M5 5H19V19H5Z',wave:'M3 10V14M7 6V18M12 3V21M17 7V17M21 10V14',restore:'M3 9H9V3M15 21V15H21M3 15H9V21M15 3V9H21'
});
