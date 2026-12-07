const $=id=>document.getElementById(id);let rows=[],page=0;const size=30;const money=x=>Number(x).toLocaleString('en-IN',{style:'currency',currency:'INR'});const cls=r=>r.decision==='Normal'?'ok':'risk';
function summary(){const test=rows.filter(r=>r.source==='Test').length;const review=rows.filter(r=>r.decision==='Review required').length;$('metrics').innerHTML=[['Test transactions',test],['Live transactions',rows.length-test],['Normal',rows.length-review],['Review required',review]].map(([k,v])=>`<div class="metric"><small>${k}</small><strong>${v.toLocaleString()}</strong></div>`).join('')}
function inspect(r,target){target.replaceChildren();const h=document.createElement('h3');h.textContent=r.decision;h.className=cls(r);target.append(h);for(const s of [r.reference,r.account+' · '+money(r.amount),r.previous_code?'Previous signature: '+r.previous_code:'No previous signature — insufficient history','Current signature: '+r.reference.slice(3,11)]){const p=document.createElement('p');p.textContent=s;target.append(p)}if(r.previous_code){const code=document.createElement('code');[...r.reference.slice(3,11)].forEach((c,i)=>{const e=document.createElement(c===r.previous_code[i]?'span':'mark');e.textContent=c;code.append(e)});target.append(code)}}
function render(){const q=$('search').value.trim().toUpperCase(),f=$('filter').value,s=$('source').value;const filtered=rows.filter(r=>(r.reference.includes(q)||r.account.includes(q))&&(f==='All decisions'||r.decision===f)&&(s==='All sources'||r.source===s));const pages=Math.max(1,Math.ceil(filtered.length/size));page=Math.min(page,pages-1);$('rows').replaceChildren();for(const r of filtered.slice(page*size,(page+1)*size)){const tr=document.createElement('tr');const td=document.createElement('td');const b=document.createElement('button');b.className='ref';b.textContent=r.reference;b.onclick=()=>{inspect(r,$('details'));$('detail').showModal()};td.append(b);tr.append(td);for(const v of [r.account,money(r.amount),r.source,r.decision]){const cell=document.createElement('td');cell.textContent=v;if(v===r.decision)cell.className=cls(r);tr.append(cell)}$('rows').append(tr)}$('page').textContent=`Page ${page+1} of ${pages} · ${filtered.length.toLocaleString()} records`;$('prev').disabled=page===0;$('next').disabled=page>=pages-1}
for(const id of ['search','filter','source'])$(id).addEventListener(id==='search'?'input':'change',()=>{page=0;render()});$('prev').onclick=()=>{page--;render()};$('next').onclick=()=>{page++;render()};$('close').onclick=()=>$('detail').close();
async function request(url,options){const res=await fetch(url,options);if(res.status===401){location.replace("/");throw Error("Session expired")}const d=await res.json();if(!res.ok)throw Error(d.error||'Request failed');return d}
request('/api/data').then(d=>{rows=[...d.live.reverse().map(r=>({...r,source:'Live'})),...d.rows.map(r=>({...r,source:'Test'}))];summary();render();$('status').textContent='AI engine ready';$('live').querySelector('button').disabled=false}).catch(e=>$('status').textContent=e.message);
$('live').onsubmit=async e=>{e.preventDefault();const b=e.target.querySelector('button');b.disabled=true;$('result').textContent='Analysing…';try{const r=await request('/api/predict',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(new FormData(e.target)))});rows.unshift({...r,source:'Live'});inspect(r,$('result'));page=0;summary();render()}catch(e){$('result').textContent=e.message}finally{b.disabled=false}};

$("logout").onclick=async()=>{try{await request("/api/logout",{method:"POST"});document.body.classList.add("leaving");setTimeout(()=>location.replace("/"),450)}catch(e){$("status").textContent=e.message}};
window.addEventListener("pageshow",async e=>{if(e.persisted){const r=await fetch("/api/session");if(!(await r.json()).authenticated)location.replace("/")}});
async function loadEmployee() {
    try {
        const data = await request('/api/session');

        if (!data.authenticated) {
            location.replace('/');
            return;
        }

        const emp = data.employee;

        if (!emp) {
            throw new Error('Employee details missing from API');
        }

        const name = emp.name || emp.employee_name || emp.user_id;

        $('profile-name').textContent = name;
        $('profile-role').textContent = emp.role;

        $('employee-name').textContent = name;
        $('employee-id').textContent = emp.user_id;
        $('employee-role').textContent = emp.role;
        $('employee-department').textContent = emp.department;

        const initials = name
            .trim()
            .split(/\s+/)
            .map(word => word[0])
            .slice(0, 2)
            .join('')
            .toUpperCase();

        $('profile-avatar').textContent = initials;

    } catch (error) {
        $('profile-name').textContent = 'Profile unavailable';
        console.error(error);
    }
}

function setProfileOpen(open) {
    $('profile-popup').classList.toggle('active', open);

    $('profile-toggle').setAttribute(
        'aria-expanded', String(open)
    );
}

$('profile-toggle').onclick = () => {
    setProfileOpen(
        !$('profile-popup').classList.contains('active')
    );
};

document.addEventListener('click', event => {
    if (!event.target.closest('.profile-container')) {
        setProfileOpen(false);
    }
});

document.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
        setProfileOpen(false);
    }
});

loadEmployee();