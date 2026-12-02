"""Mock Gemini/DINOv2 while exercising the actual FastAPI WebSocket route."""
import asyncio
from contextlib import asynccontextmanager
import os
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from fastapi.testclient import TestClient
import tests.sandbox
from server.app import app
from server import session as sessions
from server.live import live as relay


class PointingWebsocketTests(unittest.TestCase):
    def test_microphone_survives_pointing_and_auto_frames_resume(self):
        recognized=threading.Event();release=threading.Event();audio=threading.Event();video=threading.Event()
        sent=[]
        class GeminiSession:
            opening_complete=False
            async def send_client_content(self,**kwargs):sent.append(kwargs)
            async def send_realtime_input(self,**kwargs):
                if 'audio' in kwargs:audio.set()
                if 'video' in kwargs:video.set()
            async def receive(self):
                await asyncio.sleep(.01)
                if not self.opening_complete:
                    self.opening_complete=True
                    yield SimpleNamespace(session_resumption_update=None, go_away=None, tool_call=None,
                        voice_activity=None, usage_metadata=None,
                        server_content=SimpleNamespace(interrupted=None, input_transcription=None,
                            model_turn=None, output_transcription=None, turn_complete=True))
        session=GeminiSession()
        @asynccontextmanager
        async def connect(**kwargs):yield session
        fake=SimpleNamespace(aio=SimpleNamespace(live=SimpleNamespace(connect=connect)))
        def recognize(*args):
            recognized.set()
            if not release.wait(5):raise TimeoutError()
            return 'KHD_SEODANG'
        recognizer=SimpleNamespace(recognize=recognize)
        visit=sessions.create_session()
        try:
            with patch.object(relay,'make_client',return_value=fake), patch.dict(os.environ,{'GEMINI_MODEL':'mock'}), \
                 patch('server.artwork_recognizer.ArtworkRecognizer',return_value=recognizer), TestClient(app) as client:
                with client.websocket_connect('/ws/live') as ws:
                    ws.send_json({'mode':'handsfree','session_id':visit.session_id})
                    self.assertEqual(ws.receive_json()['type'],'ready')
                    self.assertEqual(ws.receive_json()['type'],'turn_complete')
                    ws.send_json({'type':'pointing_start'})
                    ws.send_json({'type':'pointing_capture','jpeg':'/9g=', 'point':{'x':.4,'y':.3}})
                    self.assertTrue(recognized.wait(3))
                    ws.send_json({'type':'frame','jpeg':'/9g='})
                    ws.send_bytes(b'\x00\x00'*1600)
                    self.assertTrue(audio.wait(3),'DINO inference must not block microphone forwarding')
                    self.assertFalse(video.is_set(),'automatic camera frame must be suppressed')
                    ws.send_json({'type':'auto_resume'})
                    release.set()
                    events=[ws.receive_json() for _ in range(3)]
                    self.assertEqual([e['type'] for e in events],['artwork','pointing_result','auto_resumed'])
                    self.assertEqual(events[0]['source'],'pointing')
                    self.assertTrue(events[1]['ok'])
                    text=sent[-1]['turns'].parts[0].text
                    self.assertIn('"introduced": false',text)
                    self.assertIn('INITIAL DESCRIPTION',text)
                    ws.send_json({'type':'frame','jpeg':'/9g='})
                    self.assertTrue(video.wait(3))
        finally:
            release.set();sessions.end_session(visit.session_id)


if __name__=='__main__':unittest.main()
