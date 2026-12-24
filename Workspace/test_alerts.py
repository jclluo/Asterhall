"""Synthetic Asterhall scheduler and native notification contracts."""
import threading
import unittest
import uuid
from unittest.mock import patch
from xml.etree import ElementTree as ET

import alerts
import io
import wave
import notice_link
import collab as c
import test_parallel


class Alerts(unittest.TestCase):
    stub = test_parallel.Tests.stub
    send = test_parallel.Tests.send
    done = test_parallel.Tests.done

    def setUp(self):
        test_parallel.Tests.setUp(self)
        self.inbox = alerts.Inbox(self.base, 41999)
        self.stub(patch.object(alerts, 'inbox', self.inbox))

    def recent(self):
        return c.state()['alerts']['recent']

    def test_three_agents_after_integration_only(self):
        def work(job, prompt, editing):
            if editing:
                (job.tree/'shared').write_text(str(job.agent))
                (job.tree/str(job.agent)).write_text('contribution')
                if self.inbox.events: raise AssertionError('Early notification')
            return 'private reply', ''
        self.stub(patch.object(c.Job,'invoke',work))
        self.send([0,1,2])
        self.done()
        self.assertEqual(len(self.recent()),1)
        event = self.recent()[0]
        self.assertEqual(event['body'],'3 agents · 3 files applied · 1 held for review')
        self.assertEqual(event['title'],'Work ready for review')
        self.assertNotIn('private reply', str(event))
        self.assertEqual(self.inbox.outbox.qsize(),1)

    def test_multi_round_and_retry(self):
        def turn(j, *_):
            if j.turn == 2 and j.agent == 1:return '', 'private error'
            return 'done', ''
        with patch.object(c.Job,'invoke',turn):
            self.send([0,1,2],mode='plan',maxRounds=3)
            self.done()
        self.assertEqual(len(self.recent()),1)
        self.assertEqual(self.recent()[0]['title'],'Plan needs attention')
        self.assertIn('2 of 3', self.recent()[0]['body'])
        row = c.state()['retries'][0]
        with patch.object(c.Job,'invoke',return_value=('done','')):
            c.action('retry-plan',dict(job=row['job'],thread='sample',project='demo',
                setting=c.state()['settings'][1],confirmed=True))
            self.done()
        self.assertEqual(len(self.recent()),2)
        self.assertEqual(self.recent()[0]['title'],'Plan finished')

    def test_concurrent_final_plan_finishes_once(self):
        gate = threading.Barrier(3,timeout=5)
        def turn(*_):
            gate.wait()
            return 'reply',''
        self.stub(patch.object(c.Job,'invoke',turn))
        self.send([0,1,2],mode='plan',maxRounds=3)
        self.done()
        self.assertEqual([r['title'] for r in self.recent()],['Plan finished'])

    def test_requests_do_not_leak_details_or_repeat_on_poll(self):
        job=c.Job('sample',1,'work','request',self.project,'',{},False)
        event=dict(id=str(uuid.uuid4()),tool='Bash',details='private command')
        job.permissions.open(event)
        job.permissions.open(event)
        self.assertEqual(len(self.recent()),1)
        self.assertNotIn('private command',str(self.recent()))
        self.assertIn(c.NAMES[1],self.recent()[0]['title'])
        self.assertEqual(job.permissions.list()[0]['details'],'private command')
        job.permissions.decide(event['id'],False)
        job.permissions.open(dict(event,id=str(uuid.uuid4())))
        self.assertEqual(len(self.recent()),2)
        self.assertEqual(self.inbox.outbox.qsize(),2)

    def test_peer_request_once(self):
        req=dict(op='send',receipt=c.uid(),title='Private title',project='demo',
                 sender='claude',to='codex',text='Private request')
        c.peer.transport(req)
        c.peer.transport(req)
        self.assertEqual(len(self.recent()),1)
        self.assertNotIn('Private',str(self.recent()))
        self.assertEqual(self.recent()[0]['thread'],c.state()['peers'][0]['thread'])

    def test_audio_and_local_link(self):
        for kind in ('permission','complete'):
            self.inbox.put(kind, 'room?&/#', 'A < B & 测试', 'open')
            event = self.recent()[0]
            xml = ET.fromstring(alerts.xml_for(event,41999))
            self.assertEqual(xml.find('.//text').text,'A < B & 测试')
            link=xml.attrib['launch']
            self.assertEqual(notice_link.parse(41999,link),event['id'])
            self.assertNotIn('room',link)
            self.assertNotIn('http',link)
            self.assertEqual(xml.find('audio').attrib,{'silent':'true'})
            with patch.object(alerts,'play') as tone,patch.object(alerts,'windows') as show:
                self.inbox.deliver(event)
                show.assert_called_once_with(event,41999)
                tone.assert_called_once_with(kind=='permission')
            with wave.open(io.BytesIO(alerts.chime(kind=='permission'))) as stream:
                self.assertEqual(stream.getframerate(),24000)
                self.assertEqual(stream.getnframes(),15600)
                self.assertGreater(max(stream.readframes(15600)),0)
        self.assertNotEqual(alerts.chime(True),alerts.chime(False))

    def test_link_validation_and_activation(self):
        self.inbox.put('complete','sample','done','test')
        event=self.recent()[0]
        url=notice_link.uri(41999,event['id'])
        for invalid in (url+'/x',url+'?cmd=run',url+'#thread',url+'%20',url+'"','https://test',None):
            self.assertIsNone(notice_link.parse(41999,invalid))
        self.assertIsNone(notice_link.parse(41991,url))
        self.assertIsNone(self.inbox.window_event('',timeout=0))
        with self.assertRaises(ValueError):self.inbox.settings({'activate':'bad'})
        self.assertTrue(self.inbox.settings({'activate':event['id']})['accepted'])
        action=self.inbox.window_event('',timeout=0)
        self.assertEqual(action['thread'],'sample')
        self.assertIsNone(self.inbox.window_event(action['id'],timeout=0))
        event['ts']=0
        with self.assertRaises(ValueError):self.inbox.activate(event['id'])

    def test_chime_burst_and_output_failure(self):
        self.inbox.put('permission','sample','review','test')
        event=self.recent()[0]
        with patch.object(alerts,'windows') as send,patch.object(alerts,'play') as play:
            self.inbox.deliver(event)
            self.inbox.deliver(event)
            self.assertEqual(send.call_count,2)
            self.assertEqual(play.call_count,1)
            play.side_effect=RuntimeError('output unavailable')
            self.inbox.deliver(dict(event,kind='test'))
            self.assertTrue(self.inbox.state()['soundFailed'])
            self.assertFalse(self.inbox.state()['failed'])

    def test_preferences_and_failure_isolation(self):
        for data in ({'test':1},{'test':True,'body':'user text'},{'desktop':1,'sound':False}):
            with self.assertRaises(ValueError):c.action('alerts', data)
        c.action('alerts',dict(desktop=False,sound=False))
        self.assertFalse(alerts.Inbox(self.base,41999).state()['desktop'])
        alerts.permission('sample','Test')
        self.assertTrue(self.inbox.outbox.empty())
        self.assertEqual(len(self.recent()),1)
        c.action('alerts',dict(desktop=True,sound=False))
        response=c.action('alerts',dict(test=True))
        event = self.inbox.outbox.get_nowait()
        self.assertEqual(event['id'],response['testId'])
        with patch.object(alerts,'windows',side_effect=OSError):
            self.inbox.deliver(event)
        self.assertTrue(self.inbox.state()['failed'])
        with patch.object(alerts,'windows') as send,patch.object(alerts,'play') as play:
            self.inbox.deliver(event)
            send.assert_called_once_with(event,41999)
            play.assert_not_called()
        self.assertFalse(self.inbox.state()['failed'])
        self.assertEqual(len(self.recent()),1)
