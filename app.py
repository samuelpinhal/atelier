import os, sqlite3, json, secrets, re, hmac, copy
from flask import Flask, request, session, jsonify, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timezone
app=Flask(__name__)
app.secret_key=os.environ['SECRET_KEY']
app.config.update(SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE='Strict',SESSION_COOKIE_SECURE=os.getenv('COOKIE_SECURE','1')=='1',MAX_CONTENT_LENGTH=4*1024*1024)
DB=os.getenv('DATABASE_PATH','data/atelier.db');os.makedirs(os.path.dirname(os.path.abspath(DB)),exist_ok=True)
def db():
 c=sqlite3.connect(DB,timeout=15);c.row_factory=sqlite3.Row;return c
with db() as c:
 c.execute('CREATE TABLE IF NOT EXISTS accounts (id TEXT PRIMARY KEY,email TEXT UNIQUE,password TEXT)')
 c.execute('CREATE TABLE IF NOT EXISTS workspace (id INTEGER PRIMARY KEY, revision INTEGER, data TEXT)')
 c.execute('INSERT OR IGNORE INTO workspace VALUES (1,0,?)',(json.dumps(dict(members=[],groups=[dict(id='g1',name='Tous les membres',members=[])],events=[],polls=[],messages=[],tasks=[],notifications=[])),))
def err(msg,status=400):return jsonify(error=msg),status
def read(c):
 r=c.execute('SELECT * FROM workspace WHERE id=1').fetchone();return json.loads(r['data']),r['revision']
def write(c,s,rev):c.execute('UPDATE workspace SET data=?,revision=? WHERE id=1',(json.dumps(s,ensure_ascii=False),rev+1))
def result(s,rev,uid):return jsonify(state={**s,'me':uid},revision=rev)
@app.before_request
def protection():
 if request.method=='POST' and not request.is_json:return err('Requête JSON requise',415)
 if request.method=='POST' and request.headers.get('Sec-Fetch-Site')=='cross-site':return err('Origine interdite',403)
@app.after_request
def headers(r):
 r.headers['X-Content-Type-Options']='nosniff';r.headers['X-Frame-Options']='DENY';r.headers['Referrer-Policy']='same-origin';r.headers['Cache-Control']='no-store';return r
@app.get('/')
def index():return send_from_directory(app.root_path,'index.html')
@app.get('/health')
def health():return jsonify(ok=True)
@app.post('/api/register')
def register():
 j=request.get_json();email=str(j.get('email','')).strip().lower();pw=str(j.get('password',''));name=str(j.get('name','')).strip();code=str(j.get('code',''))
 if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or len(email)>254 or not 10<=len(pw)<=256 or not 1<=len(name)<=100:return err('Nom, e-mail valide et mot de passe de 10 caractères minimum requis.')
 with db() as c:
  c.execute('BEGIN IMMEDIATE');s,rev=read(c);first=not s['members'];expected=os.environ['ADMIN_CODE' if first else 'INVITE_CODE']
  if not hmac.compare_digest(code.encode(),expected.encode()):return err('Code d’invitation incorrect.',403)
  if c.execute('SELECT 1 FROM accounts WHERE email=?',(email,)).fetchone():return err('Compte déjà existant.',409)
  uid=secrets.token_hex(16);c.execute('INSERT INTO accounts VALUES (?,?,?)',(uid,email,generate_password_hash(pw)));s['members'].append(dict(id=uid,name=name,role='admin' if first else 'member'));s['groups'][0]['members'].append(uid);write(c,s,rev)
 session.clear();session['uid']=uid;return jsonify(ok=True)
@app.post('/api/login')
def login():
 j=request.get_json();email=str(j.get('email','')).strip().lower();pw=str(j.get('password',''))
 with db() as c:r=c.execute('SELECT * FROM accounts WHERE email=?',(email,)).fetchone()
 if not r or len(pw)>256 or not check_password_hash(r['password'],pw):return err('Identifiants incorrects.',401)
 session.clear();session['uid']=r['id'];return jsonify(ok=True)
@app.post('/api/logout')
def logout():session.clear();return jsonify(ok=True)
def member_update(old,new,uid):
 # Reconstruct permitted changes on the authoritative snapshot, never trust submitted roles or group assignments.
 s=copy.deepcopy(old)
 def allowed(e):return any(g['id']==e['group'] and uid in g['members'] for g in old['groups'])
 for e in s['events']:
  n=next((x for x in new['events'] if x['id']==e['id']),None)
  if not n or not allowed(e):continue
  previous=e['rsvp'].get(uid);desired=n['rsvp'].get(uid)
  if desired==previous:continue
  if desired in ('yes','wait'):
   if previous not in ('yes','wait'):e['rsvp'][uid]='wait' if e['capacity'] and list(e['rsvp'].values()).count('yes')>=e['capacity'] else 'yes'
  elif desired=='no':e['rsvp'][uid]='no'
  elif desired is None:e['rsvp'].pop(uid,None)
  else:raise ValueError()
  for k,v in e['rsvp'].items():
   if v=='wait' and (not e['capacity'] or list(e['rsvp'].values()).count('yes')<e['capacity']):e['rsvp'][k]='yes'
 for p in s['polls']:
  n=next((x for x in new['polls'] if x['id']==p['id']),None)
  if n and allowed(p) and not p['closed']:
   votes=n['votes'].get(uid,[])
   if not isinstance(votes,list) or any(type(i)!=int or not 0<=i<len(p['options']) for i in votes):raise ValueError()
   if votes!=p['votes'].get(uid,[]):p['votes'][uid]=list(dict.fromkeys(votes))
 for t in s['tasks']:
  n=next((x for x in new['tasks'] if x['id']==t['id']),None)
  if n and t['assignee']==uid and type(n['done'])==bool:t['done']=n['done']
 known={m['id'] for m in old['messages']}
 for m in new['messages']:
  if m['id'] in known:continue
  if m.get('author')!=uid or not allowed(m) or not isinstance(m.get('text'),str) or not 1<=len(m['text'])<=10000:raise ValueError()
  s['messages'].append(dict(id=secrets.token_hex(16),group=m['group'],author=uid,text=m['text'],date=datetime.now(timezone.utc).isoformat()))
 if s!=old:s['notifications'].insert(0,dict(id=secrets.token_hex(16),text='Activité de '+next(m['name'] for m in s['members'] if m['id']==uid),date=datetime.now(timezone.utc).isoformat()))
 return s
@app.route('/api/state',methods=['GET','POST'])
def state():
 uid=session.get('uid')
 with db() as c:
  if request.method=='POST':c.execute('BEGIN IMMEDIATE')
  s,rev=read(c);m=next((x for x in s['members'] if x['id']==uid),None)
  if not m:return err('Connexion requise.',401)
  if request.method=='GET':return result(s,rev,uid)
  j=request.get_json()
  if j.get('revision')!=rev:return err('Les données ont changé sur un autre appareil. Réessayez après actualisation.',409)
  try:
   n=j['state'];n.pop('me',None)
   if any(not isinstance(n[k],list) for k in s):raise ValueError()
   if m['role']=='admin':
    if {x['id'] for x in n['members']}!={x['id'] for x in s['members']} or not any(x['role']=='admin' for x in n['members']):raise ValueError()
    if any(not re.fullmatch(r'[A-Za-z0-9_-]+',x['id']) for k in s for x in n[k]):raise ValueError()
    s=n
   else:s=member_update(s,n,uid)
   s['notifications']=s['notifications'][:500];write(c,s,rev)
  except (KeyError,ValueError,TypeError,AttributeError):return err('Modification invalide.')
  return result(s,rev+1,uid)
