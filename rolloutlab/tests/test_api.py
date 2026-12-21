import asyncio
from pathlib import Path
import tempfile
import unittest
import httpx
from rolloutlab.api import create_app

class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.app=create_app(Path(self.temp.name)/"api.db",admin_token="test-token")
        self.client=httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),base_url="http://test")
        self.auth={"x-admin-token":"test-token"}
    async def asyncTearDown(self):
        await self.client.aclose();self.temp.cleanup()

    async def test_admin_auth_evaluate_update_rollback(self):
        body={"enabled":True,"percentage":100,"countries":[],"denied_users":[]}
        self.assertEqual((await self.client.post('/flags/search_v2',json=body)).status_code,401)
        r=await self.client.post('/flags/search_v2',json=body,headers=self.auth)
        self.assertEqual((r.status_code,r.json()['version']),(200,1))
        self.assertEqual((await self.client.post('/flags/search_v2',json=body,headers=self.auth)).status_code,409)
        self.assertTrue((await self.client.post('/evaluate/search_v2',json={'user':'alice'})).json()['enabled'])
        self.assertEqual((await self.client.put('/flags/search_v2',json={**body,'percentage':0,'expected_version':0},headers=self.auth)).status_code,409)
        r=await self.client.put('/flags/search_v2',json={**body,'percentage':0,'expected_version':1},headers=self.auth)
        self.assertEqual(r.json()['version'],2)
        self.assertFalse((await self.client.post('/evaluate/search_v2',json={'user':'alice'})).json()['enabled'])
        r=await self.client.post('/flags/search_v2/rollback',json={'target_version':1,'expected_version':2},headers=self.auth)
        self.assertEqual((r.status_code,r.json()['version'],r.json()['percentage']),(200,3,100))
        self.assertEqual((await self.client.get('/flags/search_v2/history',headers=self.auth)).json()[-1]['action'],'rollback_to_1')

    async def test_exposure_and_errors(self):
        self.assertEqual((await self.client.post('/evaluate/absent',json={'user':'a'})).status_code,404)
        body={"enabled":True,"percentage":100,"countries":[],"denied_users":[]}
        self.assertEqual((await self.client.post('/flags/invalid key',json=body,headers=self.auth)).status_code,422)
        await self.client.post('/flags/flag_one',json=body,headers=self.auth)
        self.assertTrue((await self.client.post('/expose/flag_one',json={'user':'a'})).json()['recorded'])
        self.assertFalse((await self.client.post('/expose/flag_one',json={'user':'a'})).json()['recorded'])
        self.assertEqual((await self.client.get('/flags/flag_one/exposures',headers=self.auth)).json()[0]['unique_users'],1)

if __name__=="__main__":unittest.main()
