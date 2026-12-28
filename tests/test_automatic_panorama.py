import unittest,tempfile
from pathlib import Path
import numpy as np,cv2
from automatic_panorama import discover,largest_rectangle,fit_pair,stabilization,seam,align_records

class AutomaticPanoramaTests(unittest.TestCase):
 def test_camera_discovery_variable_count_and_duplicates(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)
   for name in ['cam-01-abcdef.mp4','cam-2.webm','cam-3.mov','notes.txt']:(p/name).touch()
   self.assertEqual(discover(p)[0],[3,2,1])
   (p/'cam-1.mp4').touch()
   with self.assertRaises(ValueError):discover(p)
 def test_crop_stays_inside_coverage(self):
  mask=np.zeros((200,300),bool);mask[15:180,30:270]=True;mask[15:50,30:70]=False
  x0,y0,x1,y1=largest_rectangle(mask);self.assertTrue(mask[y0:y1,x0:x1].all());self.assertEqual((x1-x0)%2,0);self.assertEqual((y1-y0)%2,0)
 def test_untextured_overlap_rejected(self):
  with self.assertRaises(ValueError):fit_pair(np.zeros((240,320,3),np.uint8),np.zeros((240,320,3),np.uint8))
 def test_generated_translation_recovered_without_fixture_calibration(self):
  rng=np.random.default_rng(9);a=np.zeros((360,500,3),np.uint8)
  for _ in range(250):
   x,y=rng.integers([20,20],[430,330]);cv2.circle(a,(int(x),int(y)),int(rng.integers(2,9)),tuple(int(v) for v in rng.integers(40,255,3)),-1)
  b=cv2.warpAffine(a,np.float32([[1,0,35],[0,1,7]]),(500,360));H,report=fit_pair(a,b);q=cv2.perspectiveTransform(np.float32([[[200,150]]]),H)[0,0];np.testing.assert_allclose(q,[235,157],atol=2);self.assertGreater(report['inliers'],20)
 def test_uint8_edge_penalty_does_not_overflow(self):
  a=np.full((50,80,3),120,np.uint8);mask=np.ones((50,80),bool);edge=np.zeros((50,80),np.uint8);edge[:,40]=1
  path=seam(a,a,mask,edge);self.assertEqual(len(path),50);self.assertFalse(np.any(path==40))
 def test_unrelated_textured_views_rejected(self):
  rng=np.random.default_rng(33)
  a=rng.integers(0,256,(300,400,3),dtype=np.uint8);b=rng.integers(0,256,(300,400,3),dtype=np.uint8)
  with self.assertRaises(ValueError):fit_pair(a,b)
 def test_one_plausible_sample_cannot_establish_alignment(self):
  from unittest.mock import patch
  r={'sharpSamples':[np.zeros((100,160,3),np.uint8)]*3,'sampleTimes':[0,1,2],'matchingScale':1.,'scale':1.,'size':(160,100),'times':[0,2],'motion':np.array([[1,0,0,0],[1,0,0,0]])}
  with patch('automatic_panorama.fit_pair',side_effect=[(np.eye(3),{'inliers':40}),ValueError('no overlap'),ValueError('no overlap')]):
   with self.assertRaisesRegex(ValueError,'temporally verified'):align_records(r,r)
 def test_temporally_inconsistent_models_rejected(self):
  from unittest.mock import patch
  r={'sharpSamples':[np.zeros((100,160,3),np.uint8)]*3,'sampleTimes':[0,1,2],'matchingScale':1.,'scale':1.,'size':(160,100),'times':[0,2],'motion':np.array([[1,0,0,0],[1,0,0,0]])}
  models=[]
  for dx in [-30,0,30]:
   H=np.eye(3);H[0,2]=dx;models.append((H,{'inliers':40}))
  with patch('automatic_panorama.fit_pair',side_effect=models):
   with self.assertRaisesRegex(ValueError,'disagree'):align_records(r,r)
 def test_stabilization_interpolates(self):
  record={'times':[0,1],'motion':np.array([[1,0,0,0],[1,0,10,6]])};M=stabilization(record,.5);np.testing.assert_allclose(M[:2,2],[5,3])

if __name__=='__main__':unittest.main()
