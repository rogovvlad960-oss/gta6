import copy,json,os,unittest
from unittest.mock import patch
from . import control as c
from .generate import free_edit_settings,normalize_speech

class MemoryStore:
 shared={}
 def load(self):self.data=copy.deepcopy(self.shared);return self.data
 def save(self):type(self).shared=copy.deepcopy(self.data)

class ControlTests(unittest.TestCase):
 def setUp(self):
  MemoryStore.shared={'owner_id':1,'friend_username':'jpolenov','reviewers':[1,2],'drafts':{'d':{'id':'d','version':1,'status':'review','file_id':'file','caption':'text','entities':[],'messages':[]}},'days':{},'events':[],'pending_edits':{},'costs':[]}
  self.store=patch.object(c,'Store',MemoryStore);self.store.start();self.addCleanup(self.store.stop)
 def callback(self,event,uid,action):return {'update_id':event,'callback_query':{'id':'cb','from':{'id':uid},'data':'rv:'+action+':d:1','message':{'chat':{'id':uid,'type':'private'}}}}
 def test_demo_publish_does_not_send_to_channel(self):
  with patch.object(c,'say'),patch.object(c.m,'telegram',side_effect=AssertionError('Demo cannot publish')):self.assertTrue(c.handle(self.callback(1,1,'dp'))['demo_publish_verified'])
 def test_demo_revision_only_records_feedback(self):
  with patch.object(c,'say'):
   self.assertTrue(c.handle(self.callback(1,1,'dr'))['demo_awaiting_edits'])
   result=c.handle({'update_id':2,'message':{'from':{'id':1},'chat':{'id':1,'type':'private'},'text':'субтитры ниже'}})
  self.assertTrue(result['demo_feedback_received']);self.assertEqual(MemoryStore.shared['demo_feedback'][0]['text'],'субтитры ниже')
 def test_encrypted_round_trip_hides_feedback(self):
  with patch.dict(os.environ,{'TELEGRAM_BOT_TOKEN':'dummy'}):
   box=c.pack({'feedback':'private feedback'});self.assertNotIn('private feedback',json.dumps(box));self.assertEqual(c.unpack(box),{'feedback':'private feedback'})
 def test_second_reviewer_cannot_publish_same_version_twice(self):
  msg={'message_id':10,'document':{},'chat':{'id':-100,'type':'channel','username':'lesterdossier'}}
  with patch.object(c,'say'),patch.object(c.m,'check_destination',return_value=-100),patch.object(c.m,'telegram',return_value={'ok':True,'result':msg})as telegram:
   self.assertTrue(c.handle(self.callback(1,1,'p'))['published']);self.assertTrue(c.handle(self.callback(2,2,'p'))['stale'])
  self.assertEqual(sum(x.args[0]=='sendDocument'for x in telegram.call_args_list),1)
 def test_revision_invalidates_publish_button(self):
  with patch.object(c,'say'),patch.object(c.m,'telegram'):
   self.assertTrue(c.handle(self.callback(1,1,'r'))['awaiting_edits']);self.assertTrue(c.handle(self.callback(2,2,'p'))['stale'])
 def test_group_messages_never_receive_private_balance(self):
  with patch.object(c,'balance',side_effect=AssertionError('No balance in groups')):
   self.assertEqual(c.handle({'update_id':1,'message':{'from':{'id':1},'chat':{'id':-1,'type':'group'},'text':'/balance'}})['ignored'],'private_chat_required')
 def test_unauthorized_user_does_not_publish(self):
  with patch.object(c.m,'telegram',side_effect=AssertionError('No external action')):self.assertEqual(c.handle(self.callback(1,999,'p'))['ignored'],'unapproved_sender')
 def test_friend_can_bind_once_after_start(self):
  MemoryStore.shared['reviewers']=[1]
  update={'update_id':1,'message':{'from':{'id':3,'username':'jpolenov'},'chat':{'id':3,'type':'private'},'text':'/start'}}
  MemoryStore.shared['drafts']={}
  with patch.object(c,'say'):self.assertTrue(c.handle(update)['started'])
  self.assertEqual(MemoryStore.shared['friend_id'],3)
  update['update_id']=2;update['message']['from']['id']=4;update['message']['chat']['id']=4
  self.assertEqual(c.handle(update)['ignored'],'unapproved_sender')
 def test_balance_count_is_explicit_estimate(self):
  s=MemoryStore();s.load();s.data['costs']=[{'usd':.95}]
  with patch.object(c,'balance',return_value=2.18):text=c.money_text(s,.95)
  self.assertIn('$2.18',text);self.assertIn('Примерно 2',text);self.assertIn('оценка',text)
 def test_paid_voice_edit_never_auto_runs(self):self.assertIsNone(free_edit_settings('поменяй голос и ударение',{}))
 def test_free_caption_edit(self):
  s=free_edit_settings('субтитры уменьши на 20% и опусти ниже',{});self.assertEqual(s['subtitle_size'],42);self.assertEqual(s['subtitle_y'],1520)
 def test_known_stress_is_explicit(self):self.assertIn('пога́с',normalize_speech('GTA 6 погас'))

class PaidGuardsTests(unittest.TestCase):
 def setUp(self):
  MemoryStore.shared={'days':{'day':{'balance_before':2,'jobs':{}}},'costs':[]};self.p=patch('lester_daily.generate.Store',MemoryStore);self.p.start();self.addCleanup(self.p.stop)
 def test_disabled_setup_never_calls_paid_provider(self):
  from .generate import initial
  with patch('lester_daily.generate.h.balance',side_effect=AssertionError('No provider while disabled')),patch.dict(c.CONFIG,{'enabled':False}):self.assertEqual(initial()['idle'],'setup_required_no_paid_generation')
 def test_same_paid_stage_is_not_submitted_twice(self):
  from .generate import paid
  with patch('lester_daily.generate.h.balance',return_value=2),patch('lester_daily.generate.h.api',return_value={'data':{'id':'one'}})as api:
   self.assertEqual(paid('day','voice',{},'/v3/voices/speech',.2),paid('day','voice',{},'/v3/voices/speech',.2));self.assertEqual(api.call_count,1)
 def test_unknown_paid_result_is_not_retried(self):
  from .generate import paid
  MemoryStore.shared['days']['day']['jobs']['voice']={'estimate':.2,'status':'started'}
  with patch('lester_daily.generate.h.api',side_effect=AssertionError('No paid retry')):
   with self.assertRaisesRegex(RuntimeError,'uncertain_provider_submission'):paid('day','voice',{},'/v3/voices/speech',.2)
 def test_reservations_enforce_daily_limit_before_provider_call(self):
  from .generate import paid
  MemoryStore.shared['days']['day']['jobs']['old']={'estimate':1.4,'status':'submitted'}
  with patch('lester_daily.generate.h.balance',return_value=2),patch('lester_daily.generate.h.api',side_effect=AssertionError('No over-budget call')):
   with self.assertRaisesRegex(RuntimeError,'daily_budget_guard'):paid('day','voice',{},'/v3/voices/speech',.2)
