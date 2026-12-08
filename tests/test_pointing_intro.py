"""Pointing must preserve the latest main automatic introduction contract."""
import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from server import session as sessions
from server.content import load_artworks, load_comparisons
from server.live.live_conversation import LiveConversation
from server.live.pointing import PointingSelection
from server.visit_log import NullLog


class PointingIntroTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.visit=sessions.create_session()
        self.conv=LiveConversation(mode='handsfree', artwork_id='', profile={}, visit=self.visit,
            artworks=load_artworks(), comparisons=load_comparisons(), resume_store={},
            vlog=NullLog())
        self.sent=[]
        async def send(**kwargs):self.sent.append(kwargs)
        self.selection=PointingSelection(self.conv,None,lambda:SimpleNamespace(send_client_content=send))
        self.results=[]
        answer=self.conv.answer_tool_call
        def capture(call,via):
            result=answer(call,via);self.results.append(result);return result
        self.conv.answer_tool_call=capture

    async def select(self,found):
        self.selection.recognizer=SimpleNamespace(recognize=lambda *args:found)
        with patch.dict(os.environ,{'GEMINI_MODEL':'test-model'}):
            await self.selection.handle({'type':'pointing_capture','jpeg':'/9g=', 'point':{'x':.4,'y':.3}})
            await self.selection.task

    async def test_first_repeat_and_return(self):
        await self.select('KHD_SEODANG')
        self.assertFalse(self.results[-1]['introduced'])
        self.assertIn('INITIAL DESCRIPTION:',self.results[-1]['initial_description'])
        self.assertFalse(self.results[-1]['returned_from_another_painting'])
        await self.select('KHD_SEODANG')
        self.assertTrue(self.results[-1]['introduced'])
        self.assertFalse(self.results[-1]['returned_from_another_painting'])
        await self.select('KHD_SSIREUM')
        await self.select('KHD_SEODANG')
        self.assertTrue(self.results[-1]['introduced'])
        self.assertTrue(self.results[-1]['returned_from_another_painting'])
        text=self.sent[0]['turns'].parts[0].text
        self.assertIn('without calling report_current_artwork again',text)

    async def test_uncertain_never_introduces_and_blocks_old_facts(self):
        await self.select('KHD_SEODANG')
        introduced=set(self.conv.introduced)
        await self.select('unknown')
        self.assertEqual(self.conv.state['artwork_id'],'')
        self.assertEqual(self.conv.introduced,introduced)
        result=self.conv.answer_tool_call(SimpleNamespace(name='lookup_facts',args={}),via='function')
        self.assertFalse(result['ok'])

    async def asyncTearDown(self):
        await self.selection.close()
        sessions.end_session(self.visit.session_id)


if __name__=='__main__':unittest.main()
