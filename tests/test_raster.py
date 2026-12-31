"""Renderer and pre-slice geometry tests (no display or printer required)."""
import math
import unittest
import numpy as np
from blasfemia.raster import Frame,packed,support_columns,column_mesh
from blasfemia.scene import Placed,make_asset

def overhang_asset():
    poly=[(0,0),(12,0),(12,20),(36,20),(36,28),(0,28)]
    vertices=[(x,y,z) for y in (0,24) for x,z in poly];faces=[]
    for a,b,c in [(0,1,2),(0,2,5),(2,3,4),(2,4,5)]:
        faces.extend([(a,b,c),(a+6,c+6,b+6)])
    for i in range(6):
        j=(i+1)%6;faces.extend([(i,i+6,j+6),(i,j+6,j)])
    return make_asset('Mensola.stl',np.asarray(vertices)[np.asarray(faces)])

def duct_asset():
    # 24 x 24 x 16 mm duct, X 4..20, Z 4..12 open through Y.
    cells={(x,y,z) for x in range(6) for y in range(6) for z in range(4) if x in (0,5) or z in (0,3)}
    triangles=[]
    faces=[((1,0,0),[(1,0,0),(1,1,0),(1,1,1),(1,0,1)]),((-1,0,0),[(0,0,0),(0,0,1),(0,1,1),(0,1,0)]),((0,1,0),[(0,1,0),(0,1,1),(1,1,1),(1,1,0)]),((0,-1,0),[(0,0,0),(1,0,0),(1,0,1),(0,0,1)]),((0,0,1),[(0,0,1),(1,0,1),(1,1,1),(0,1,1)]),((0,0,-1),[(0,0,0),(0,1,0),(1,1,0),(1,0,0)])]
    for cell in sorted(cells):
        for d,vertices in faces:
            if tuple(a+b for a,b in zip(cell,d)) in cells:continue
            v=(np.asarray(vertices)+np.asarray(cell))*4
            triangles.extend([v[[0,1,2]],v[[0,2,3]]])
    return make_asset('duct.stl',np.asarray(triangles))

class RasterTests(unittest.TestCase):
    def test_depth_and_picking_are_order_independent(self):
        tri=np.array([[[4,4,1],[50,4,1],[4,50,1]],[[4,4,5],[50,4,5],[4,50,5]]],np.float32)
        colors=packed([[255,30,30],[20,20,255]])
        for order in ([0,1],[1,0]):
            frame=Frame(64,64);frame.triangles(tri[order],colors[order],np.array(order))
            self.assertEqual(frame.image[12,12],colors[0]);self.assertEqual(frame.pick[12,12],0)
            self.assertEqual(frame.image[60,60],0)
    def test_mesh_does_not_leave_triangle_seams(self):
        tri=np.array([[[2,2,1],[62,2,1],[62,62,1]],[[2,2,1],[62,62,1],[2,62,1]]],np.float32)
        frame=Frame(64,64);frame.triangles(tri,packed([[200,150,80],[200,150,80]]),[0,1])
        self.assertEqual(np.count_nonzero(frame.image[2:62,2:62]),3600)
    def test_strokes_occlude_and_are_opaque(self):
        frame=Frame(64,64);v=np.array([[[8,30,1],[56,30,1]],[[32,4,4],[32,60,4]]],np.float32)
        frame.strokes(v,packed([[255,100,20],[20,100,255]]),[3,3],4)
        self.assertEqual(frame.image[30,32]>>24,255);self.assertGreater((frame.image[30,32]>>16)&255,frame.image[30,32]&255)
        self.assertTrue(np.all(np.isin(frame.image>>24,[0,255])))
    def test_support_columns_under_overhang_only(self):
        obj=Placed(overhang_asset());cols=support_columns([obj],45,2.5,.2,True)
        self.assertGreater(len(cols),20);self.assertTrue(np.all(cols[:,0]>obj.box[0]+12-.001));self.assertTrue(np.allclose(cols[:,2],0));self.assertTrue(np.allclose(cols[:,3],19.8,atol=.001))
        self.assertEqual(column_mesh(cols).shape,(len(cols)*12,3,3));self.assertEqual(len(support_columns([obj.move(rx=180)],45,2.5,.2,True)),0)
        # Rotation/translation modifies the geometrical estimate.
        moved=support_columns([obj.move(x=100)],45,2.5,.2,True)
        self.assertAlmostEqual(moved[:,0].mean()-cols[:,0].mean(),25,places=3)
    def test_buildplate_only_does_not_place_support_inside_solid(self):
        obj=Placed(overhang_asset());a=support_columns([obj],45,2.5,.2,False)
        self.assertTrue(np.all(a[:,3]>a[:,2]))

    def test_blocked_faces_are_not_support_targets(self):
        obj=Placed(overhang_asset());t=obj.world();n=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
        marked=frozenset(map(int,np.flatnonzero((n[:,2]<0)&(t[:,:,2].mean(axis=1)>1))))
        self.assertTrue(marked);self.assertGreater(len(support_columns([obj],40,3.5,.25,True)),0)
        self.assertEqual(len(support_columns([obj.move(blocked=marked)],40,3.5,.25,True)),0)

    def test_occluded_faces_vs_open_overhang(self):
        from blasfemia.raster import occluded_support_faces
        a=Placed(duct_asset());t=a.world();n=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
        roof=set(map(int,np.flatnonzero((n[:,2]<0)&(np.abs(t[:,:,2].mean(axis=1)-12)<.001))))
        self.assertTrue(roof)
        self.assertEqual(occluded_support_faces(a),roof)
        self.assertFalse(occluded_support_faces(Placed(overhang_asset())))
