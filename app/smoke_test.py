import urllib.request, urllib.error, json, http.cookiejar
base='http://127.0.0.1:8765'
cj=http.cookiejar.CookieJar(); op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
def req(path, data=None, method=None, headers=None):
    body=json.dumps(data,ensure_ascii=False).encode() if isinstance(data,dict) else data
    q=urllib.request.Request(base+path,data=body,headers=headers or {},method=method)
    try:
        r=op.open(q); return r.status,r.read(),r.headers
    except urllib.error.HTTPError as e:return e.code,e.read(),e.headers

def post(path,d): return req(path,d,'POST',{'Content-Type':'application/json'})
checks=[]
# App document delivery and browser assets
s,b,_=req('/');checks.append(('メイン画面取得',s==200 and 'GROUP ACTIVITY' in b.decode()))
s,b,_=post('/api/login',{'username':'2026034','password':'demo1234'});checks.append(('学生ログイン',s==200));u=json.loads(b)['user']
s,b,_=req('/api/dashboard'); dash=json.loads(b);checks.append(('グループ・会議一覧',s==200 and len(dash['groups'])>0 and len(dash['meetings'])>0));mid=dash['meetings'][0]['meeting_id'];gid=dash['groups'][0]['group_id']
s,b,_=post('/api/meeting/join',{'meeting_id':mid});checks.append(('会議参加と記録',s==200))
s,b,_=post('/api/memo',{'meeting_id':mid,'text':'テスト発言の要点'});checks.append(('発言メモ保存',s==200))
s,b,_=post('/api/memo',{'meeting_id':mid,'text':'   '});checks.append(('空メモの拒否',s==400))
s,b,_=req('/api/meeting/'+str(mid));d=json.loads(b);checks.append(('保存後の再取得',s==200 and any(x['memo_content']=='テスト発言の要点' for x in d['memos'])))
s,b,_=req('/api/upload/file',b'hello evidence', 'POST',{'Content-Type':'application/octet-stream','X-Meeting-Id':str(mid),'X-File-Name':'test.txt'});checks.append(('ファイルアップロード',s==200))
s,b,_=req('/api/meeting/'+str(mid));d=json.loads(b);fid=d['files'][0]['file_id'];checks.append(('投稿者・時刻の記録',bool(d['files'][0]['student_name'] and d['files'][0]['uploaded_at'])))
s,b,_=req('/api/download/file/'+str(fid));checks.append(('ファイルダウンロード',s==200 and b==b'hello evidence'))
s,b,_=req('/api/export.csv?meeting_id='+str(mid));checks.append(('活動ログCSV',s==200 and b'file_upload' in b))
s,b,_=post('/api/invite/join',{'code':'INVALID'});checks.append(('不正招待コード拒否',s==400))
s,b,_=post('/api/evaluation',{'meeting_id':mid,'student_id':'2026034','rating':5});checks.append(('自己評価拒否',s==400))
# Verify server reinitialization seed creds by a second distinct user session, including teacher permissions
cj2=http.cookiejar.CookieJar();op2=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj2))
def req2(path,data=None):
 body=json.dumps(data,ensure_ascii=False).encode() if data is not None else None; q=urllib.request.Request(base+path,data=body,headers={'Content-Type':'application/json'} if body else {});return op2.open(q)
r=req2('/api/login',{'username':'teacher','password':'demo1234'});teacher=json.loads(r.read());checks.append(('教員ログイン',r.status==200))
for name,ok in checks: print(('OK' if ok else 'NG')+'\t'+name)
print('TOTAL',len(checks),'OK',sum(v for _,v in checks),'NG',sum(not v for _,v in checks))

