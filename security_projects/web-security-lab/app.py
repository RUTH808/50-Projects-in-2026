"""Local-only two-mode SQL injection and XSS teaching lab."""
import argparse
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import sqlite3
from urllib.parse import parse_qs, urlsplit

def make_db():
    db=sqlite3.connect(':memory:',check_same_thread=False)
    db.execute('CREATE TABLE users (username TEXT PRIMARY KEY, password TEXT NOT NULL)')
    db.execute('INSERT INTO users VALUES (?,?)',('analyst','demo-pass'))
    db.execute('INSERT INTO users VALUES (?,?)',('admin','not-the-demo-password'))
    db.commit();return db

def authenticate(db,username,password,mode):
    if mode=='vulnerable':
        # Deliberately unsafe for this local teaching fixture.
        sql=f"SELECT username FROM users WHERE username = '{username}' AND password = '{password}'"
        try: row=db.execute(sql).fetchone()
        except sqlite3.Error: return None
    else:
        row=db.execute('SELECT username FROM users WHERE username = ? AND password = ?',
                       (username,password)).fetchone()
    return row[0] if row else None

def handler(mode,db):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path=urlsplit(self.path);q=parse_qs(path.query,keep_blank_values=True)
            if path.path=='/':
                body='<h1>Local Security Lab</h1><p>Try /search?q=hello and /login?user=analyst&password=demo-pass</p>'
                status=200
            elif path.path=='/search':
                term=q.get('q',[''])[0]
                body=f'<h1>Search</h1><p>Results for: {term if mode=="vulnerable" else escape(term)}</p>'
                status=200
            elif path.path=='/login':
                user=authenticate(db,q.get('user',[''])[0],q.get('password',[''])[0],mode)
                body=f'<h1>{"Welcome " + escape(user) if user else "Login failed"}</h1>'
                status=200 if user else 401
            else:body='<h1>Not found</h1>';status=404
            payload=body.encode('utf-8');self.send_response(status)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Content-Length',str(len(payload)))
            if mode=='fixed':
                self.send_header('X-Content-Type-Options','nosniff')
                self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'self'")
            self.end_headers();self.wfile.write(payload)
        def log_message(self,*args):pass
    return Handler

def serve(mode='fixed',port=8080):
    if mode not in {'fixed','vulnerable'}:raise ValueError('invalid mode')
    db=make_db()
    server=ThreadingHTTPServer(('127.0.0.1',port),handler(mode,db))
    server.daemon_threads=True
    return server,db

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--mode',choices=['fixed','vulnerable'],default='fixed')
    p.add_argument('--port',type=int,default=8080);a=p.parse_args()
    server,db=serve(a.mode,a.port)
    try:
        print(f'{a.mode} lab at http://127.0.0.1:{a.port}/',flush=True)
        server.serve_forever()
    finally:server.server_close();db.close()
