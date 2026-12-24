import unittest,copy
import visual_measurements as vm

class VisualEvidence(unittest.TestCase):
    def setUp(self):
        self.transcript={'segments':[{'start':0,'end':10,'text':'50.04 millimeters'}]}
        self.frames=[{'seconds':7.5}]
        self.answer={'subject':'Synthetic battery','summary':'Across the upper housing','question':'','intent':'','measurements':[{
            'dimension':'outside width','region':'upper housing','value_mm':50.04,'source':'spoken',
            'seconds':0,'quotation':'50.04 millimeters','frame_seconds':7.5,
            'contacts':'Opposite outer side walls','certainty':'visible'}]}
    def check(self):vm.check(self.answer,self.transcript,self.frames,10)
    def test_visual_feature_does_not_need_spoken_label(self):self.check()
    def test_example_edit_cannot_become_intent(self):
        self.answer['intent']='Make this 2 mm thicker'
        with self.assertRaises(ValueError):self.check()
    def test_invented_frame_rejected(self):
        self.answer['measurements'][0]['frame_seconds']=8
        with self.assertRaises(ValueError):self.check()
    def test_wrong_spoken_number_rejected(self):
        self.answer['measurements'][0]['value_mm']=79.2
        with self.assertRaises(ValueError):self.check()
    def test_contacts_required_for_visible_association(self):
        self.answer['measurements'][0]['contacts']=''
        with self.assertRaises(ValueError):self.check()
    def test_frame_from_other_observation_rejected(self):
        self.frames=[{'seconds':17}];self.answer['measurements'][0]['frame_seconds']=17
        with self.assertRaises(ValueError):self.check()
    def test_audio_cannot_claim_visible_contacts(self):
        self.frames=[];self.answer['measurements'][0]['frame_seconds']=-1
        with self.assertRaises(ValueError):self.check()
    def test_prompt_does_not_supply_example_edit(self):
        self.assertNotIn('2 mm',vm.prompt(self.transcript,self.frames,'capture')['task'])
    def test_one_reading_cannot_create_multiple_dimensions(self):
        self.answer['measurements'].append(copy.deepcopy(self.answer['measurements'][0]))
        with self.assertRaises(ValueError):self.check()
    def test_uncertainty_cannot_be_silently_dismissed(self):
        self.answer['measurements'][0]['certainty']='uncertain'
        with self.assertRaises(ValueError):self.check()
        self.answer['question']='Is the partly hidden jaw against the upper side wall?'
        self.check()

if __name__=='__main__':unittest.main()
