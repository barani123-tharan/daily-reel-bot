import unittest
import character_factory as f
import relationship

class VisualTests(unittest.TestCase):
    def test_rotation(self):
        history=[]
        for i in range(20):
            data=relationship._fallback('relationship',[])
            data['character_seed']='same seed'
            sig=f.plan(data,history)
            for old in history[-5:]:
                self.assertNotEqual(sig['setting_ids'][0],old['setting_ids'][0])
                self.assertNotEqual(sig['palette_id'],old['palette_id'])
                self.assertFalse(set(sig['character_hashes']) & set(old['character_hashes']))
                self.assertNotEqual(sig['layout_pattern'],old['layout_pattern'])
            history.append(sig)
    def test_sanitizer(self):
        self.assertTrue(f.sanitize_svg('<circle cx="20" cy="20" r="10" fill="#ffffff"/>'))
        for raw in ['<script/>','<image href="https://example.org"/>','<circle onload="alert(1)"/>','<path fill="url(#x)"/>','<!DOCTYPE x>','<foreignObject/>','<g style="color:red"/>']:
            self.assertEqual(f.sanitize_svg(raw),'')
    def test_settings(self):
        data=relationship._fallback('psychology',[]); f.plan(data,[]); scene=data['scenes'][0]
        for setting in f.SETTINGS:
            scene['setting']=setting
            for phase in range(3): self.assertIn('width="1080" height="1920"',f.render(scene,0,phase))
    def test_traits(self):
        c=f.character('x',{'hair':'bun','skin':'invalid'})
        self.assertEqual(c['hair'],'bun'); self.assertIn(c['skin'],f.TRAITS['skin'])
        for expression in f.EXPRESSIONS: self.assertIn('<ellipse',f.person(c,0,0,1,expression,'phone'))

if __name__=='__main__': unittest.main()
