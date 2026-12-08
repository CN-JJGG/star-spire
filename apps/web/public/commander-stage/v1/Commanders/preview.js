const frame = document.querySelector('iframe');
const actor = document.querySelector('#actor');
const format = document.querySelector('#format');
const motion = document.querySelector('#motion');
const status = document.querySelector('#status');
const url = new URL('stage.html', document.baseURI);
let request = 0, moving = true, ready = false;
const post = data => frame.contentWindow.postMessage(data, location.origin);
const requested = new URLSearchParams(location.search).get('id');
if ([...actor.options].some(o => o.value === requested)) actor.value = requested;
function select() {
    if (!ready) return;
    status.dataset.state = 'loading'; status.textContent = '载入中';
    post({type:'select', id:actor.value, request:++request});
}
window.addEventListener('message', event => {
    if (event.source !== frame.contentWindow || event.origin !== location.origin) return;
    const message = event.data;
    if (message?.type === 'ready') {
        ready = true; motion.disabled = false;
        post({type:'motion', value:moving}); select();
    } else if (message?.type === 'loaded' && message.request === request) {
        status.textContent = actor.selectedOptions[0].text; status.dataset.state = 'loaded';
    } else if (message?.type === 'failed' && (message.request == null || message.request === request)) {
        status.textContent = '载入失败 · '+message.error; status.dataset.state = 'failed';
    }
});
actor.onchange = select;
format.onchange = () => { document.querySelector('#viewport').dataset.format = format.value; };
motion.onclick = () => { moving=!moving;post({type:'motion',value:moving});motion.textContent=moving?'暂停':'播放'; };
try {
    const response = await fetch(url);
    if (!response.ok) throw Error('HTTP '+response.status);
    const html = await response.text();
    const shim = '<script>window.chrome={webview:{postMessage:m=>parent.postMessage(m,location.origin),addEventListener:(_,fn)=>window.addEventListener("message",e=>{if(e.source===parent&&e.origin===location.origin)fn(e)})}};<\/script>';
    const doc=frame.contentDocument;doc.open();
    doc.write(html.replace(/<!doctype[^>]*>/i, m => m+'<base href="'+new URL('.',url).href+'">').replace(/<script/i,shim+'<script'));
    doc.close();
    doc.documentElement.style.background='radial-gradient(ellipse at 25% 27%,#263e54,#101e2c 58%,#081019)';
} catch(error) {status.textContent='载入失败 · '+error.message;status.dataset.state='failed';}
