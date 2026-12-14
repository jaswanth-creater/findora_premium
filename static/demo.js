// Local simulation only. No server or access control.
async function demoRequest(path, options={}) {
 const key='findora.demo.v1';
 const db=JSON.parse(localStorage.getItem(key)||'{"users":[],"items":[]}');
 const user=db.users.find(u=>u.id===db.uid);
 const data=options.body instanceof FormData?Object.fromEntries(options.body):JSON.parse(options.body||'{}');
 const fail=error=>Response.json({error},{status:400});
 const save=(value={})=>{
   try {localStorage.setItem(key,JSON.stringify(db));return Response.json(value)}
   catch {return fail('Browser storage full. Try a smaller photo or clear demo data.')}
 };
 const rows=db.items.map(i=>({...i,is_owner:i.uid===db.uid}));
 const email=data.email?.toLowerCase();
 if(path==='/api/register'||path==='/api/login'){
   const account=db.users.find(u=>u.email===email);
   const salt=account?.salt||crypto.randomUUID();
   const bytes=s=>new TextEncoder().encode(s);
   const password=await crypto.subtle.importKey('raw',bytes(data.password),'PBKDF2',false,['deriveBits']);
   const hash=String(new Uint8Array(await crypto.subtle.deriveBits({name:'PBKDF2',salt:bytes(salt),iterations:200000,hash:'SHA-256'},password,256)));
   if(path==='/api/register'){
     if(account)return fail('Email already registered in this browser.');
     db.users.push({id:crypto.randomUUID(),email,name:data.name,salt,hash});
     return save({message:'Demo account created. Sign in now.'});
   }
   if(!account||account.hash!==hash)return fail('Check your demo email and password.');
   db.uid=account.id;return save();
 }
 if(path==='/api/me')return Response.json({logged_in:!!user,name:user?.name});
 if(path==='/api/logout'){delete db.uid;return save()}
 if(path==='/api/items'&&!options.body)return Response.json(rows);
 if(path==='/api/security/login'){
   if(data.password!=='demo')return fail('Enter demo to continue.');
   db.staff=true;return save();
 }
 if(path==='/api/security/logout'){db.staff=false;return save()}
 if(path.startsWith('/api/security/')){
   if(!db.staff)return fail('Sign in to the demo desk.');
   if(path.endsWith('/items'))return Response.json(rows);
   const item=db.items.find(i=>i.id===Number(data.item_id));
   if(!item?.code||item.code!==data.code||Date.now()>item.expiry)return fail('Invalid or expired code.');
   item.returned=true;delete item.code;return save({message:'Item marked returned.'});
 }
 if(!user)return fail('Sign in first.');
 if(path==='/api/my-items')return Response.json(rows.filter(i=>i.is_owner));
 if(path==='/api/items'){
   const {photo,...fields}=data;
   if(photo){
     if(!/^image\/(png|jpeg|webp)$/.test(photo.type)||photo.size>2500000)return fail('Use a PNG, JPEG or WebP under 2.5 MB.');
     fields.image_url=await new Promise((resolve,reject)=>{
       const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=reject;reader.readAsDataURL(photo);
     });
   }
   db.items.unshift({...fields,id:db.items.length+1,uid:user.id,returned:false});
   return save();
 }
 const item=db.items.find(i=>path==='/api/items/'+i.id+'/handover/start'&&i.uid===user.id&&!i.returned&&i.item_type==='Found');
 if(!item)return fail('Report unavailable.');
 item.code=String(100000+Math.floor(Math.random()*900000));
 item.expiry=Date.now()+1800000;item.claim_status='Code issued';
 return save({code:item.code});
}
