import os
os.environ.setdefault("TCT_API_KEY", "a"*48)
import unittest
from unittest.mock import patch
from render import validate
from api import KEY
class ServiceValidation(unittest.TestCase):
    def test_secret_is_required(self):
        self.assertGreaterEqual(len(KEY),32)
    @patch("render.socket.getaddrinfo",return_value=[(None,None,None,None,("8.8.8.8",443))])
    def test_public_plan_validated(self,unused):
        self.assertEqual(validate({"aspect":"9:16","fps":25,"clips":[{"scene_number":1,"src":"https://example.com/1.mp4","duration_seconds":10,"keep_audio":False}],"voiceovers":[]}), (720,1280))
if __name__ == "__main__": unittest.main()
