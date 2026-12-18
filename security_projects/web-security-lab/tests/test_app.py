import sys
from pathlib import Path
import threading
import unittest
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import serve

class WebSecurityTests(unittest.TestCase):
    def setUp(self):
        self.servers=[]
        for mode in ('vulnerable','fixed'):
            server,db=serve(mode,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            self.servers.append((server,db,thread))
    def tearDown(self):
        for server,db,thread in self.servers:
            server.shutdown();thread.join(timeout=3);server.server_close();db.close()
    def get(self,index,path,params=None):
        server=self.servers[index][0]
        url=f'http://127.0.0.1:{server.server_port}{path}'
        if params:url+='?'+urlencode(params)
        try:
            with urlopen(url,timeout=3) as r:return r.status,r.read().decode(),dict(r.headers)
        except HTTPError as e:return e.code,e.read().decode(),dict(e.headers)
    def test_normal_login_works_both_modes(self):
        for i in (0,1):self.assertEqual(self.get(i,'/login',{'user':'analyst','password':'demo-pass'})[0],200)
    def test_sql_injection_bypass_only_vulnerable(self):
        attack={'user':"admin' --",'password':'wrong'}
        self.assertEqual(self.get(0,'/login',attack)[0],200)
        self.assertEqual(self.get(1,'/login',attack)[0],401)
    def test_reflected_markup_escaped_in_fixed_mode(self):
        probe='<b>probe</b>'
        self.assertIn(probe,self.get(0,'/search',{'q':probe})[1])
        self.assertNotIn(probe,self.get(1,'/search',{'q':probe})[1])
        self.assertIn('&lt;b&gt;probe&lt;/b&gt;',self.get(1,'/search',{'q':probe})[1])
    def test_fixed_headers_and_unknown_route(self):
        self.assertIn('Content-Security-Policy',self.get(1,'/')[2])
        self.assertEqual(self.get(1,'/missing')[0],404)

if __name__=='__main__':unittest.main()
