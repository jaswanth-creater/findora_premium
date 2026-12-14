import os
import tempfile
import unittest
from pathlib import Path
import app as project

class Workflow(unittest.TestCase):
    def test_workflow(self):
        with tempfile.TemporaryDirectory() as folder:
            original = project.DATABASE
            project.DATABASE = str(Path(folder) / 'test.db')
            try:
                project.create_tables()
                os.environ['ADMIN_PASSWORD'] = 'test-only-password'
                c = project.app.test_client()
                for page in ('/', '/login', '/security'):
                    self.assertEqual(c.get(page).status_code, 200)
                credentials = {'email':'test@example.com','password':'test-password'}
                self.assertEqual(c.post('/api/register',json=dict(credentials,name='Test')).status_code,201)
                self.assertEqual(c.post('/api/login',json=credentials).status_code,200)
                self.assertEqual(c.post('/api/items',data={'name':'Notebook','item_type':'Found','category':'Books','location':'Library','description':'Blue cover'}).status_code,201)
                item=c.get('/api/my-items').json[0]
                code=c.post(f"/api/items/{item['id']}/handover/start").json['code']
                staff=project.app.test_client()
                self.assertEqual(staff.post('/api/security/login',json={'password':'test-only-password'}).status_code,200)
                self.assertEqual(staff.post('/api/security/verify',json={'item_id':item['id'],'code':code}).status_code,200)
                self.assertTrue(c.get('/api/items').json[0]['returned'])
            finally:
                project.DATABASE=original
