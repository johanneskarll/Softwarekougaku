"""Local group activity app using the project's SQLite schema (stdlib only)."""
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import sqlite3, json, hashlib, hmac, secrets, datetime, mimetypes, os, csv, io

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
DB = ROOT / 'data' / 'group_activity.sqlite3'
FILES = ROOT / 'uploads'
SCHEMA = PROJECT / 'D班_database_schema.sql'
COOKIE = 'ga_session'
sessions = {}
MAX_UPLOAD = 20 * 1024 * 1024

def now(): return datetime.datetime.now().astimezone().isoformat(timespec='seconds')
def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
def pw_hash(p, salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+':'+hashlib.pbkdf2_hmac('sha256',p.encode(),salt.encode(),180000).hex()
def check_pw(p, value):
    try: salt,digest=value.split(':',1); return hmac.compare_digest(digest,hashlib.pbkdf2_hmac('sha256',p.encode(),salt.encode(),180000).hex())
    except Exception: return False
def init():
    c=connect()
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='classes'").fetchone():
        c.executescript(SCHEMA.read_text(encoding='utf-8-sig'))
    if c.execute('SELECT count(*) FROM user_accounts').fetchone()[0]==0:
        c.execute("INSERT INTO classes VALUES ('4EI','情報工学科',4)")
        c.execute("INSERT INTO teachers VALUES ('T001','田中先生','teacher@example.local')")
        for sid,name in [('2026034','カール'),('2026016','中川'),('2026023','前川'),('2026024','美咲')]:
            c.execute('INSERT INTO students VALUES (?,?,?)',(sid,name,'4EI'))
            c.execute('INSERT INTO user_accounts(username,password_hash,role,student_id) VALUES (?,?,?,?)',(sid,pw_hash('demo1234'),'student',sid))
        c.execute('INSERT INTO user_accounts(username,password_hash,role,teacher_id) VALUES (?,?,?,?)',('teacher',pw_hash('demo1234'),'teacher','T001'))
        c.execute("INSERT INTO courses VALUES ('C001','ソフトウェア工学','T001',4,'2026年度')")
        for i,sid in enumerate(['2026034','2026016','2026023','2026024']):
            c.execute('INSERT INTO enrollments VALUES (?,?,?,?)',(f'E{i+1:03}',sid,'C001',now()))
        c.execute("INSERT INTO groups VALUES ('G003','D班','C001')")
        for i,sid in enumerate(['2026034','2026016','2026023','2026024']): c.execute('INSERT INTO group_memberships VALUES (?,?,?,?)',(f'M{i+1:03}','G003',sid,now()))
        c.execute("INSERT INTO meetings(group_id,session_no,meeting_title,started_at,status) VALUES ('G003',1,'設計レビュー',?,'ongoing')",(now(),))
        c.execute("INSERT INTO invitations(group_id,created_by_student_id,invite_code,expires_at) VALUES ('G003','2026034','DEMO-D2026',?)",((datetime.datetime.now()+datetime.timedelta(days=30)).astimezone().isoformat(timespec='seconds'),))
    c.commit(); c.close()

class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw): super().__init__(*a,directory=str(ROOT/'static'),**kw)
    def log_message(self,fmt,*args): print('%s %s'%(self.log_date_time_string(),fmt%args))
    def send_json(self,obj,status=200,headers=None):
        data=json.dumps(obj,ensure_ascii=False).encode(); self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Content-Length',str(len(data)))
        for k,v in (headers or {}).items(): self.send_header(k,v)
        self.end_headers(); self.wfile.write(data)
    def body(self):
        n=int(self.headers.get('Content-Length','0'))
        if n>MAX_UPLOAD: raise ValueError('ファイルは20MB以下にしてください')
        return self.rfile.read(n)
    def data(self): return json.loads(self.body() or b'{}')
    def auth(self):
        sid=self.headers.get('Cookie','').split(COOKIE+'=')[-1].split(';')[0] if COOKIE+'=' in self.headers.get('Cookie','') else ''
        return sessions.get(sid)
    def require(self):
        u=self.auth()
        if not u: self.send_json({'error':'ログインしてください'},401); return None
        return u
    def do_GET(self):
        path=urlparse(self.path).path
        if not path.startswith('/api/'):
            if path=='/': self.path='/index.html'
            return super().do_GET()
        if path=='/api/me': return self.send_json({'user':self.auth()})
        if path=='/api/logout':
            sid=self.headers.get('Cookie','').split(COOKIE+'=')[-1].split(';')[0]; sessions.pop(sid,None); return self.send_json({'ok':True},headers={'Set-Cookie':f'{COOKIE}=; Max-Age=0; HttpOnly; SameSite=Lax; Path=/'})
        u=self.require()
        if not u:return
        c=connect()
        try:
            if path=='/api/dashboard':
                if u['role']=='student':
                    groups=[dict(r) for r in c.execute("SELECT g.group_id,g.group_name,co.course_name FROM groups g JOIN courses co USING(course_id) JOIN group_memberships gm USING(group_id) WHERE gm.student_id=?",(u['student_id'],))]
                    meetings=[dict(r) for r in c.execute("SELECT m.meeting_id,m.session_no,m.meeting_title,m.status,m.started_at,g.group_name FROM meetings m JOIN groups g USING(group_id) JOIN group_memberships gm USING(group_id) WHERE gm.student_id=? ORDER BY m.meeting_id DESC",(u['student_id'],))]
                    people=[dict(r) for r in c.execute("SELECT student_id,student_name FROM students WHERE student_id IN (SELECT student_id FROM group_memberships WHERE group_id IN (SELECT group_id FROM group_memberships WHERE student_id=?))",(u['student_id'],))]
                else:
                    groups=[dict(r) for r in c.execute('SELECT g.group_id,g.group_name,co.course_name FROM groups g JOIN courses co USING(course_id)')]
                    meetings=[dict(r) for r in c.execute('SELECT m.meeting_id,m.session_no,m.meeting_title,m.status,m.started_at,g.group_name FROM meetings m JOIN groups g USING(group_id) ORDER BY m.meeting_id DESC')]; people=[]
                reports=[]
                if u['role']=='teacher':
                    reports=[dict(r) for r in c.execute("SELECT tr.report_id,tr.meeting_id,tr.report_content,tr.status,tr.created_at,s.student_name FROM teacher_reports tr JOIN students s ON s.student_id=tr.reporter_student_id WHERE tr.teacher_id=? ORDER BY tr.report_id DESC",(u['teacher_id'],))]
                return self.send_json({'groups':groups,'meetings':meetings,'people':people,'reports':reports})
            if path.startswith('/api/meeting/'):
                mid=int(path.rsplit('/',1)[1]); m=c.execute('SELECT m.*,g.group_name FROM meetings m JOIN groups g USING(group_id) WHERE meeting_id=?',(mid,)).fetchone()
                if not m:return self.send_json({'error':'会議が見つかりません'},404)
                def rows(sql,args):return [dict(x) for x in c.execute(sql,args)]
                return self.send_json({'meeting':dict(m),'participants':rows('SELECT s.student_id,s.student_name,mp.joined_at,mp.left_at FROM meeting_participants mp JOIN students s USING(student_id) WHERE mp.meeting_id=?',(mid,)),'files':rows('SELECT f.file_id,f.file_name,f.uploaded_at,s.student_name FROM shared_files f JOIN students s ON s.student_id=f.uploader_student_id WHERE f.meeting_id=? ORDER BY f.file_id DESC',(mid,)),'recordings':rows('SELECT r.recording_id,r.started_at,r.ended_at,s.student_name FROM recordings r JOIN students s USING(student_id) WHERE r.meeting_id=? ORDER BY r.recording_id DESC',(mid,)),'memos':rows('SELECT m.memo_id,m.memo_content,m.created_at,s.student_name FROM utterance_memos m JOIN students s ON s.student_id=m.speaker_student_id WHERE m.meeting_id=? ORDER BY m.memo_id DESC',(mid,)),'evaluations':rows('SELECT e.*,s.student_name FROM peer_evaluations e JOIN students s ON s.student_id=e.evaluated_student_id WHERE e.meeting_id=?',(mid,))})
            if path=='/api/export.csv':
                mid=int(parse_qs(urlparse(self.path).query).get('meeting_id',['0'])[0]); out=io.StringIO(); w=csv.writer(out); w.writerow(['日時','メンバー','イベント','詳細'])
                for r in c.execute('SELECT a.occurred_at,s.student_name,a.event_type,a.details FROM activity_logs a JOIN students s USING(student_id) WHERE meeting_id=? ORDER BY occurred_at',(mid,)):w.writerow(tuple(r))
                b=out.getvalue().encode('utf-8-sig'); self.send_response(200);self.send_header('Content-Type','text/csv; charset=utf-8');self.send_header('Content-Disposition',f'attachment; filename="activity-{mid}.csv"');self.send_header('Content-Length',str(len(b)));self.end_headers();return self.wfile.write(b)
            if path.startswith('/api/download/file/') or path.startswith('/api/download/recording/'):
                typ,ident=path.split('/')[-2:]; table='shared_files' if typ=='file' else 'recordings'; key='file_id' if typ=='file' else 'recording_id'; col='storage_path' if typ=='file' else 'file_path'
                r=c.execute(f'SELECT {col} AS p'+(',file_name AS n' if typ=='file' else " ,'録音.webm' AS n")+f' FROM {table} WHERE {key}=?',(int(ident),)).fetchone()
                if not r:return self.send_json({'error':'ファイルがありません'},404)
                fp=FILES/r['p']
                if not fp.is_file():return self.send_json({'error':'保存ファイルがありません'},404)
                b=fp.read_bytes(); self.send_response(200);self.send_header('Content-Type',mimetypes.guess_type(r['n'])[0] or 'application/octet-stream');self.send_header('Content-Disposition',f'attachment; filename="{r["n"]}"');self.send_header('Content-Length',str(len(b)));self.end_headers();return self.wfile.write(b)
            self.send_json({'error':'見つかりません'},404)
        finally:c.close()
    def do_POST(self):
        path=urlparse(self.path).path
        if path=='/api/login':
            d=self.data(); c=connect();r=c.execute('SELECT a.*,s.student_name,t.teacher_name FROM user_accounts a LEFT JOIN students s USING(student_id) LEFT JOIN teachers t USING(teacher_id) WHERE username=?',(str(d.get('username','')),)).fetchone();c.close()
            if not r or not check_pw(str(d.get('password','')),r['password_hash']):return self.send_json({'error':'ユーザー名またはパスワードが違います'},401)
            u={'username':r['username'],'role':r['role'],'name':r['student_name'] or r['teacher_name'],'student_id':r['student_id'],'teacher_id':r['teacher_id']}; sid=secrets.token_urlsafe(32);sessions[sid]=u
            return self.send_json({'user':u},headers={'Set-Cookie':f'{COOKIE}={sid}; HttpOnly; SameSite=Lax; Path=/'})
        u=self.require()
        if not u:return
        c=connect()
        try:
            d=self.data() if not path.startswith('/api/upload/') else {}
            if path=='/api/meeting/create':
                if u['role']!='student':return self.send_json({'error':'学生アカウントが必要です'},403)
                gid=str(d.get('group_id','')); g=c.execute('SELECT 1 FROM group_memberships WHERE group_id=? AND student_id=?',(gid,u['student_id'])).fetchone()
                if not g:return self.send_json({'error':'所属グループを指定してください'},403)
                n=c.execute('SELECT COALESCE(MAX(session_no),0)+1 FROM meetings WHERE group_id=?',(gid,)).fetchone()[0];cur=c.execute("INSERT INTO meetings(group_id,session_no,meeting_title,started_at,status) VALUES (?,?,?,?, 'ongoing')",(gid,n,str(d.get('title','ミーティング'))[:120],now()));c.commit();return self.send_json({'meeting_id':cur.lastrowid})
            if path=='/api/meeting/join':
                mid=int(d.get('meeting_id',0)); sid=u.get('student_id')
                if not sid:return self.send_json({'error':'学生のみ参加できます'},403)
                ok=c.execute('SELECT 1 FROM meetings m JOIN group_memberships gm USING(group_id) WHERE m.meeting_id=? AND gm.student_id=?',(mid,sid)).fetchone()
                if not ok:return self.send_json({'error':'会議または所属が確認できません'},403)
                c.execute('INSERT OR IGNORE INTO meeting_participants(meeting_id,student_id,joined_at) VALUES (?,?,?)',(mid,sid,now()));c.execute("INSERT INTO activity_logs(meeting_id,student_id,event_type,occurred_at) VALUES (?,?,'join',?)",(mid,sid,now()));c.commit();return self.send_json({'ok':True})
            if path=='/api/memo':
                mid=int(d.get('meeting_id',0)); text=str(d.get('text','')).strip()
                if not text or len(text)>2000:return self.send_json({'error':'メモは1〜2000文字で入力してください'},400)
                sid=u.get('student_id');c.execute('INSERT OR IGNORE INTO meeting_participants VALUES (?,?,?,NULL)',(mid,sid,now()));c.execute('INSERT INTO utterance_memos(meeting_id,speaker_student_id,memo_content,created_at) VALUES (?,?,?,?)',(mid,sid,text,now()));c.execute("INSERT INTO activity_logs(meeting_id,student_id,event_type,occurred_at,details) VALUES (?,?,'memo',?,?)",(mid,sid,now(),text[:100]));c.commit();return self.send_json({'ok':True})
            if path=='/api/activity':
                mid=int(d.get('meeting_id',0)); et=str(d.get('event_type',''))[:40];detail=str(d.get('details',''))[:300]
                if u.get('student_id'):c.execute('INSERT OR IGNORE INTO meeting_participants VALUES (?,?,?,NULL)',(mid,u['student_id'],now()));c.execute('INSERT INTO activity_logs(meeting_id,student_id,event_type,occurred_at,duration_seconds,details) VALUES (?,?,?,?,?,?)',(mid,u['student_id'],et,now(),d.get('duration_seconds'),detail));c.commit()
                return self.send_json({'ok':True})
            if path=='/api/meeting/status':
                if d.get('status') not in ('finished','ongoing'):return self.send_json({'error':'状態が不正です'},400)
                c.execute('UPDATE meetings SET status=?,ended_at=? WHERE meeting_id=?',(d['status'],now() if d['status']=='finished' else None,int(d.get('meeting_id',0))));c.commit();return self.send_json({'ok':True})
            if path=='/api/evaluation':
                mid=int(d.get('meeting_id',0)); target=str(d.get('student_id','')); rating=int(d.get('rating',0)); comment=str(d.get('comment',''))[:1000]
                if not u.get('student_id') or target==u['student_id']:return self.send_json({'error':'自分以外の参加メンバーを選択してください'},400)
                if rating not in range(1,6):return self.send_json({'error':'評価は1〜5です'},400)
                c.execute('INSERT OR IGNORE INTO meeting_participants VALUES (?,?,?,NULL)',(mid,u['student_id'],now()));c.execute('INSERT OR IGNORE INTO meeting_participants VALUES (?,?,?,NULL)',(mid,target,now()));c.execute('INSERT INTO peer_evaluations(meeting_id,evaluator_student_id,evaluated_student_id,rating,comment,created_at) VALUES (?,?,?,?,?,?)',(mid,u['student_id'],target,rating,comment,now()));c.commit();return self.send_json({'ok':True})
            if path=='/api/report':
                if not u.get('student_id'):return self.send_json({'error':'学生アカウントが必要です'},403)
                text=str(d.get('text','')).strip()
                if not text:return self.send_json({'error':'報告内容を入力してください'},400)
                c.execute('INSERT OR IGNORE INTO meeting_participants VALUES (?,?,?,NULL)',(int(d.get('meeting_id',0)),u['student_id'],now()));teacher=c.execute('SELECT teacher_id FROM courses JOIN groups USING(course_id) JOIN meetings USING(group_id) WHERE meeting_id=?',(int(d.get('meeting_id',0)),)).fetchone()
                if not teacher:return self.send_json({'error':'会議がありません'},404)
                c.execute('INSERT INTO teacher_reports(meeting_id,reporter_student_id,teacher_id,report_content,created_at) VALUES (?,?,?,?,?)',(int(d['meeting_id']),u['student_id'],teacher[0],text[:2000],now()));c.commit();return self.send_json({'ok':True})
            if path=='/api/report/status':
                if u['role']!='teacher':return self.send_json({'error':'教員のみ変更できます'},403)
                c.execute('UPDATE teacher_reports SET status=? WHERE report_id=?',(str(d.get('status',''))[:40],int(d.get('report_id',0))));c.commit();return self.send_json({'ok':True})
            if path=='/api/invite':
                sid=u.get('student_id');gid=str(d.get('group_id','')); code=secrets.token_urlsafe(7).upper()
                if not sid:return self.send_json({'error':'学生のみ招待できます'},403)
                if not c.execute('SELECT 1 FROM group_memberships WHERE group_id=? AND student_id=?',(gid,sid)).fetchone():return self.send_json({'error':'グループ所属が必要です'},403)
                c.execute('INSERT INTO invitations(group_id,created_by_student_id,invite_code,expires_at) VALUES (?,?,?,?)',(gid,sid,code,(datetime.datetime.now()+datetime.timedelta(days=1)).astimezone().isoformat(timespec='seconds')));c.commit();return self.send_json({'code':code})
            if path=='/api/invite/join':
                code=str(d.get('code','')).strip();inv=c.execute('SELECT * FROM invitations WHERE invite_code=? AND is_active=1 AND expires_at>?',(code,now())).fetchone()
                if not inv:return self.send_json({'error':'招待コードが無効または期限切れです'},400)
                sid=u.get('student_id')
                if not sid:return self.send_json({'error':'学生のみ参加できます'},403)
                c.execute('INSERT OR IGNORE INTO group_memberships VALUES (?,?,?,?)',(f'M{secrets.token_hex(6)}',inv['group_id'],sid,now()));c.commit();return self.send_json({'ok':True})
            if path.startswith('/api/upload/'):return self.upload(path,u,c)
            self.send_json({'error':'見つかりません'},404)
        except (ValueError,sqlite3.IntegrityError) as e: self.send_json({'error':str(e) or '入力内容を確認してください'},400)
        finally:c.close()
    def upload(self,path,u,c):
        if u['role']!='student':return self.send_json({'error':'学生アカウントが必要です'},403)
        sid=u['student_id'];mid=int(self.headers.get('X-Meeting-Id','0'));kind=path.rsplit('/',1)[-1];raw=self.body();name=os.path.basename(self.headers.get('X-File-Name','upload.bin'))[:180]
        if not raw:return self.send_json({'error':'空のファイルは保存できません'},400)
        c.execute('INSERT OR IGNORE INTO meeting_participants VALUES (?,?,?,NULL)',(mid,sid,now()));FILES.mkdir(parents=True,exist_ok=True);key=secrets.token_hex(16)+('.webm' if kind=='recording' else Path(name).suffix[:12]);(FILES/key).write_bytes(raw)
        if kind=='file':c.execute('INSERT INTO shared_files(meeting_id,uploader_student_id,file_name,storage_path,uploaded_at) VALUES (?,?,?,?,?)',(mid,sid,name,key,now()));c.execute("INSERT INTO activity_logs(meeting_id,student_id,event_type,occurred_at,details) VALUES (?,?,'file_upload',?,?)",(mid,sid,now(),name))
        elif kind=='recording':
            consent=self.headers.get('X-Consent')=='yes'
            if not consent:(FILES/key).unlink(missing_ok=True);return self.send_json({'error':'録音同意が必要です'},400)
            cur=c.execute("INSERT INTO recordings(meeting_id,student_id,file_path,started_at,ended_at,consent_status) VALUES (?,?,?,?,?,?)",(mid,sid,key,self.headers.get('X-Started-At',now()),now(),'蜷梧э'));c.execute("INSERT INTO activity_logs(meeting_id,student_id,event_type,occurred_at,details) VALUES (?,?,'recording_saved',?,?)",(mid,sid,now(),'同意済み録音'))
        else:return self.send_json({'error':'種類が不正です'},400)
        c.commit();return self.send_json({'ok':True})

if __name__=='__main__':
    init(); print(f'アプリ起動: http://127.0.0.1:{os.environ.get("APP_PORT","8765")}')
    ThreadingHTTPServer(('127.0.0.1',int(os.environ.get('APP_PORT','8765'))),Handler).serve_forever()
