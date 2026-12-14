const form = document.getElementById("itemForm");
const itemList = document.getElementById("itemList");
const searchInput = document.getElementById("searchInput");
const filterType = document.getElementById("filterType");
const accountNotice = document.getElementById("accountNotice");
const accountLink = document.getElementById("accountLink");
let items = [];
for(const option of document.getElementById("category").options) if(option.value) document.getElementById("categoryFilter").add(new Option(option.text,option.value));
for(const id of ["categoryFilter","statusFilter","sortFilter"]) document.getElementById(id).addEventListener("change",()=>displayItems());
document.getElementById("themeToggle").onclick=()=>document.body.classList.toggle("dark");
let currentUser = null;

async function requestJSON(url, options={}) {
    const response = await fetch(url, options);
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.error || "Something went wrong.");
    return result;
}

async function loadAccount() {
    try {
        currentUser = await requestJSON("/api/me");
        if (currentUser.logged_in) {
            accountLink.textContent = "Hi, " + currentUser.name;
            accountLink.href = "#items"; accountLink.onclick=loadMyReports;
            accountNotice.innerHTML = "";
            const label = document.createElement("span");
            label.textContent = "Signed in as " + currentUser.name + ". ";
            const logout = document.createElement("button");
            logout.className = "inline-action";
            logout.textContent = "Sign out";
            logout.addEventListener("click", async () => {
                try { await requestJSON("/api/logout", {method:"POST"}); location.reload(); } catch(err) { notify(err.message,true); }
            });
            const myReports = document.createElement("button");
            myReports.className = "inline-action";
            myReports.textContent = "View my reports";
            myReports.addEventListener("click", loadMyReports);
            accountNotice.append(label, myReports, document.createTextNode(" "), logout);
        } else {
            accountLink.href="/login"; accountNotice.textContent = "Sign in to submit reports and manage items you have found.";
        }
    } catch (_) {
        accountNotice.textContent = "Sign in to submit reports and manage your reports.";
    }
}


async function loadMyReports() {
    const panel=document.getElementById("myReportsPanel");
    const root=document.getElementById("myReportsList");
    panel.hidden=false; root.innerHTML="Loading your reports…";
    try {
        const reports=await requestJSON("/api/my-items");
        root.innerHTML="";
        if(!reports.length){root.textContent="You have not submitted any reports yet.";return;}
        reports.forEach(item=>{
            const card=document.createElement("div");card.className="my-report-row";
            const title=makeText("strong","","#"+item.id+" · "+item.name);
            const detail=makeText("span","",item.item_type+" · "+item.location);
            const status=makeText("span",item.returned?"status returned":"status",item.returned?"Returned":(item.claim_status==="Code issued"?"Hand-over code issued":"Active"));
            card.append(title,detail,status);root.append(card);
        });
    } catch(err) { root.textContent=err.message; }
}
document.getElementById("closeMyReports").addEventListener("click",()=>{
    document.getElementById("myReportsPanel").hidden=true;
});

function words(value) {
    return (value || "").toLowerCase().replace(/[^a-z0-9\s]/g, " ")
        .split(/\s+/).filter(word => word.length > 2);
}
function overlapScore(first, second) {
    const a = new Set(words(first)), b = new Set(words(second));
    if (!a.size || !b.size) return 0;
    let common = 0;
    a.forEach(word => { if (b.has(word)) common += 1; });
    return common / Math.max(a.size, b.size);
}
function findPossibleMatch(item) {
    if (item.returned) return null;
    const oppositeType = item.item_type === "Lost" ? "Found" : "Lost";
    let best = null, bestScore = 0;
    items.forEach(candidate => {
        if (candidate.id === item.id || candidate.returned || candidate.item_type !== oppositeType) return;
        let score = 0;
        if ((item.category || "").toLowerCase() === (candidate.category || "").toLowerCase()) score += 2;
        if (overlapScore(item.location, candidate.location) >= 0.5) score += 2;
        score += overlapScore(item.name, candidate.name) * 3;
        score += overlapScore(item.description, candidate.description) * 1.5;
        if (score > bestScore) { bestScore = score; best = candidate; }
    });
    return bestScore >= 2.5 ? {item:best, score:bestScore} : null;
}

function makeText(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    element.textContent = text;
    return element;
}
function displayItems() {
    itemList.innerHTML = "";
    const search = searchInput.value.toLowerCase().trim();
    const filter = filterType.value;
    const filtered = items.filter(item => {
        const category = document.getElementById("categoryFilter").value;
        const status = document.getElementById("statusFilter").value;
        if(category !== "All" && item.category !== category) return false;
        if(status !== "All" && (item.returned ? "Returned" : "Active") !== status) return false;
        const all = [item.name,item.location,item.category,item.description].join(" ").toLowerCase();
        return all.includes(search) && (filter === "All" || item.item_type === filter);
    });
    if (!filtered.length) {
        itemList.appendChild(makeText("p","empty-state","No matching reports yet. Try another search or filter."));
        return;
    }
    if(document.getElementById("sortFilter").value === "old") filtered.reverse();
    filtered.forEach(item => {
        const card = document.createElement("article"); card.className = "item-card";
        const top = document.createElement("div"); top.className = "item-card-top";
        top.append(makeText("span","report-type "+(item.item_type==="Lost"?"report-lost":"report-found"),item.item_type.toUpperCase()+" ITEM"),
                    makeText("span","report-id","REPORT #"+item.id));
        card.append(top);
        if (item.image_url) {
            const img = document.createElement("img");
            img.src=item.image_url; img.alt="Photo of "+item.name; img.className="item-photo";
            img.loading="lazy"; img.addEventListener("error",()=>img.replaceWith(makeText("p","empty-state","Photo unavailable"))); card.append(img);
        }
        card.append(
            makeText("h3","",item.name),
            makeText("p","item-meta","Category · "+item.category),
            makeText("p","item-meta","Location · "+item.location),
            makeText("p","item-description",item.description || "No additional description provided."),
            makeText("span",item.returned?"status returned":"status",item.returned?"Returned":"Active report")
        );
        const match=findPossibleMatch(item);
        if (match) {
            const box=document.createElement("div"); box.className="possible-match";
            box.append(makeText("strong","","✦ Possible related report"),
                       makeText("span","",match.item.name+" · "+match.item.location),
                       makeText("small","","Suggested from report details — confirm ownership in person."));
            card.append(box);
        }
        if (currentUser && currentUser.logged_in && item.is_owner && !item.returned && item.item_type==="Found") {
            const handover=document.createElement("button");
            handover.textContent="Create hand-over code";
            handover.addEventListener("click",async()=>{
                try {
                    const result=await requestJSON(`/api/items/${item.id}/handover/start`,{method:"POST"});
                    document.getElementById("codeText").textContent = `Report #${item.id}: ${result.code}. Expires in 30 minutes. Share only with the intended claimant.`; document.getElementById("codeDialog").showModal();
                } catch(err) { alert(err.message); }
            });
            card.append(handover);
        }
        itemList.append(card);
    });
}
async function loadItems() {
    try {
        items=await requestJSON("/api/items");
        document.getElementById("metricTotal").textContent=items.length;
        document.getElementById("metricActive").textContent=items.filter(i=>!i.returned).length;
        document.getElementById("metricReturned").textContent=items.filter(i=>i.returned).length;
        document.getElementById("totalCount").textContent=items.length;
        document.getElementById("activeCount").textContent=items.filter(i=>!i.returned).length;
        document.getElementById("returnedCount").textContent=items.filter(i=>i.returned).length;
        displayItems();
    } catch(err) {
        itemList.innerHTML="";
        itemList.appendChild(makeText("p","empty-state","Unable to load reports. Please refresh and try again."));
        console.error(err);
    }
}
form.addEventListener("submit",async event=>{
    event.preventDefault();
    const submit=form.querySelector("button[type=submit]");
    if(submit.disabled)return;
    if(!currentUser?.logged_in){notify("Please sign in before submitting a report.",true);return;}
    submit.disabled=true;submit.textContent="Submitting…";
    const data=new FormData();
    data.append("name",document.getElementById("itemName").value.trim());
    data.append("item_type",document.getElementById("itemType").value);
    data.append("category",document.getElementById("category").value);
    data.append("location",document.getElementById("location").value.trim());
    data.append("description",document.getElementById("description").value.trim());
    const photo=document.getElementById("photo").files[0];
    if(photo) data.append("photo",photo);
    try {
        await requestJSON("/api/items",{method:"POST",body:data});
        notify("Your report has been submitted.");
        form.reset(); clearPreview(); await loadItems();
    } catch(err) { notify(err.message,true); } finally { submit.disabled=false; submit.textContent="Submit report ↗"; }
});
searchInput.addEventListener("input",displayItems);
filterType.addEventListener("change",displayItems);
loadAccount().then(loadItems);

let toastTimer;
function notify(message,error=false){let node=document.getElementById("toast");if(!node){node=makeText("div","feedback toast","");node.id="toast";node.setAttribute("role","status");document.body.append(node);}node.className="feedback toast"+(error?" error":"");node.textContent=message;node.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>node.hidden=true,6500);}
let previewURL;const preview=document.getElementById("photoPreview");
function clearPreview(){if(previewURL)URL.revokeObjectURL(previewURL);previewURL=null;preview.removeAttribute("src");preview.hidden=true;}
document.getElementById("photo").addEventListener("change",e=>{clearPreview();const file=e.target.files[0];if(!file)return;if(file.size>5*1024*1024||! /\.(jpg|jpeg|png|webp)$/i.test(file.name)){e.target.value="";notify("Choose a JPG, PNG or WEBP image under 5 MB.",true);return;}previewURL=URL.createObjectURL(file);preview.src=previewURL;preview.hidden=false;});
