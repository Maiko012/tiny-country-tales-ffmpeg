import unittest
from unittest.mock import patch
from render import validate

PLAN={"aspect":"9:16","fps":25,"clips":[{"scene_number":1,"src":"https://example.com/a.mp4","duration_seconds":10,"keep_audio":True}],"voiceovers":[]}
PUBLIC=[(None,None,None,None,("8.8.8.8",443))]
class RendererValidation(unittest.TestCase):
    @patch("render.socket.getaddrinfo",return_value=PUBLIC)
    def test_valid(self,_):
        self.assertEqual(validate(PLAN),(720,1280))
    def test_http_rejected(self):
        with self.assertRaises(ValueError):
            validate({**PLAN,"clips":[{**PLAN["clips"][0],"src":"http://example.com/a.mp4"}]})
    @patch("render.socket.getaddrinfo",return_value=PUBLIC)
    def test_duration_rejected(self,_):
        with self.assertRaises(ValueError):
            validate({**PLAN,"clips":[{**PLAN["clips"][0],"duration_seconds":-1}]})
    @patch("render.socket.getaddrinfo",return_value=PUBLIC)
    def test_late_voice_rejected(self,_):
        with self.assertRaises(ValueError):
            validate({**PLAN,"voiceovers":[{"src":"https://example.com/a.wav","start":11}]})
if __name__=="__main__":
    unittest.main()
