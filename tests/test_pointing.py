"""Offline integration tests; no Gemini request or model download."""
import asyncio
import base64
import io
import os
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from PIL import Image
from server.artwork_recognizer import ArtworkRecognizer, KANG_REFERENCE_ID
from server.live.pointing import PointingSelection, point_coordinates
from server.live.live_conversation import LiveConversation


class RecognizerTests(unittest.TestCase):
    def test_thresholds_and_pointing_crop(self):
        encoded=io.BytesIO();Image.new('RGB',(100,100)).save(encoded,format='JPEG')
        r=ArtworkRecognizer({})
        hit={'artwork_id':'ref','score':.59}
        class Index:
            def search(self,*args,**kwargs):return [hit]
        r.__dict__['candidates']=(Index(),{'ref':'work',KANG_REFERENCE_ID:'kang'})
        with patch('server.artwork_recognizer.locate_artwork',return_value=(0,0,1,1)) as locate:
            self.assertEqual(r.recognize(encoded.getvalue(),None,'configured-model',{'point':{'x':.4,'y':.3}}),'unknown')
            self.assertIn('only the artwork',locate.call_args.args[3])
            hit['score']=.60
            self.assertEqual(r.recognize(encoded.getvalue(),None,'configured-model'),'work')
            hit.update(artwork_id=KANG_REFERENCE_ID,score=.84)
            self.assertEqual(r.recognize(encoded.getvalue(),None,'configured-model'),'unknown')
            hit['score']=.85
            self.assertEqual(r.recognize(encoded.getvalue(),None,'configured-model'),'kang')

    def test_invalid_points(self):
        for v in [None,{}, {'x':True,'y':0}, {'x':float('nan'),'y':0}, {'x':2,'y':0}]:
            with self.assertRaises(ValueError):point_coordinates(v)


def complete(coro):
    """Drive coroutines whose scheduling/network edges are mocked, without OS sockets."""
    try:
        coro.send(None)
    except StopIteration as end:
        return end.value
    raise AssertionError("unexpected asynchronous I/O")


class SelectionTests(unittest.TestCase):
    def conv(self):
        state={'pointing_locked':False,'pointing_pending':False,'pointing_artwork':'',
               'artwork_id':'old','comparison_id':'old','latest_frame':b'old','last_jpeg':b'old'}
        c=SimpleNamespace(state=state,artworks={'work':{}},to_browser=asyncio.Queue())
        def answer(call,via):
            found=call.args['artwork_id']
            c.state['artwork_id']=found if found in c.artworks else ''
            return {'artwork_id':found}
        c.answer_tool_call=answer
        return c

    def test_priority_failure_resume_and_single_inflight(self):
        c=self.conv();p=PointingSelection(c,None,lambda:None)
        queued=[];calls=[]
        def recognize(*args):calls.append(args);return 'unknown'
        async def thread(fn,*args):return fn(*args)
        p.recognizer=SimpleNamespace(recognize=recognize)
        data={'type':'pointing_capture','jpeg':base64.b64encode(b'\xff\xd8test').decode(),'point':{'x':.4,'y':.3}}
        with patch.dict(os.environ,{'GEMINI_MODEL':'configured-model'}), patch('asyncio.create_task',side_effect=queued.append), patch('asyncio.to_thread',thread):
            complete(p.handle({'type':'pointing_start'}))
            self.assertTrue(c.state['pointing_locked']);self.assertIsNone(c.state['latest_frame'])
            complete(p.handle(data));complete(p.handle(data));complete(p.handle({'type':'auto_resume'}))
            self.assertTrue(c.state['pointing_locked'],'resume must wait for in-flight pointing')
            self.assertEqual(len(queued),1);complete(queued[0])
        self.assertEqual(len(calls),1);self.assertEqual(c.state['artwork_id'],'')
        self.assertFalse(c.state['pointing_locked'])
        events=[]
        while not c.to_browser.empty():events.append(c.to_browser.get_nowait()[1])
        self.assertEqual(events[0]['type'],'pointing_result');self.assertFalse(events[0]['ok'])
        self.assertEqual(events[-1]['type'],'auto_resumed')

    def test_success_and_exception(self):
        for found in ['work',None]:
            c=self.conv();p=PointingSelection(c,None,lambda:None)
            def recognize(*args):
                if found is None:raise RuntimeError('private details')
                return found
            p.recognizer=SimpleNamespace(recognize=recognize)
            queued=[]
            async def thread(fn,*args):return fn(*args)
            with patch.dict(os.environ,{'GEMINI_MODEL':'configured-model'}), patch('asyncio.create_task',side_effect=queued.append), patch('asyncio.to_thread',thread):
                complete(p.handle({'type':'pointing_capture','jpeg':'/9g=', 'point':{'x':0,'y':1}}))
                complete(queued[0])
            event=c.to_browser.get_nowait()[1]
            self.assertEqual(event['ok'],found=='work');self.assertNotIn('private',str(event))
            self.assertEqual(c.state['artwork_id'],found or '')
            self.assertFalse(c.state['pointing_pending']);complete(p.close())

    def test_late_automatic_tool_cannot_replace_selection(self):
        # Exercise the actual conversation tool guard before any facts/DB lookup.
        c=object.__new__(LiveConversation)
        c.state={'pointing_locked':True,'pointing_artwork':''}
        result=c.answer_tool_call(SimpleNamespace(name='report_current_artwork',args={'artwork_id':'old'}))
        self.assertEqual(result['artwork_id'],'unknown')
        self.assertFalse(c.answer_tool_call(SimpleNamespace(name='report_comparison',args={}))['ok'])

if __name__=='__main__':unittest.main()
