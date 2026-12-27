import bpy, math, sys
from mathutils import Vector
from math import sin,cos,pi
from pathlib import Path
out=Path(sys.argv[sys.argv.index('--')+1])
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
def mat(name,color,metal=0,rough=.42):
 m=bpy.data.materials.new(name);m.diffuse_color=(*color,1);m.use_nodes=True
 p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(*color,1);p.inputs['Metallic'].default_value=metal;p.inputs['Roughness'].default_value=rough
 return m
black=mat('Polypropylene noir',(.034,.042,.049),.02,.36)
rim=mat('Bordure anthracite',(.065,.08,.09),.02,.32)
panel=mat('Panneau aluminium peint',(.17,.21,.23),.25,.36)
metal=mat('Acier inox',(.62,.67,.70),.8,.24)
brass=mat('Laiton',(.58,.39,.13),.65,.25)
rubber=mat('Caoutchouc',(.012,.017,.021),0,.6)
blue=mat('Tube bleu',(.014,.24,.64),.1,.28)
teal=mat('Tube bleu clair',(.035,.49,.79),.05,.34)
white=mat('Marquage',(.83,.9,.92),0,.4)
green=mat('Bouton OK',(.06,.43,.20),.05,.35)
red=mat('Bouton STOP',(.72,.035,.025),.05,.35)
darkblue=mat('Ecran',(.009,.028,.055),.15,.22)
screenink=mat('Ecran texte',(.22,.8,.93),0,.4)
p=screenink.node_tree.nodes.get('Principled BSDF');p.inputs['Emission Color'].default_value=(.22,.8,.93,1);p.inputs['Emission Strength'].default_value=.5
def box(name,loc,dim,ma,bevel=.045):
 bpy.ops.mesh.primitive_cube_add(size=1,location=loc);o=bpy.context.object;o.name=name;o.dimensions=dim;bpy.ops.object.transform_apply(location=False,rotation=False,scale=True);o.data.materials.append(ma)
 if bevel:
  mod=o.modifiers.new('Arrondi','BEVEL');mod.width=bevel;mod.segments=3;mod=o.modifiers.new('Normales','WEIGHTED_NORMAL')
 return o
def cyl(name,loc,r,depth,ma,axis='z',vertices=48):
 rot={'z':(0,0,0),'x':(0,pi/2,0),'y':(pi/2,0,0)}[axis]
 bpy.ops.mesh.primitive_cylinder_add(vertices=vertices,radius=r,depth=depth,location=loc,rotation=rot);o=bpy.context.object;o.name=name;o.data.materials.append(ma)
 mod=o.modifiers.new('Bords arrondis','BEVEL');mod.width=.012;mod.segments=2
 o.modifiers.new('Normales','WEIGHTED_NORMAL')
 return o
def tube(name,pts,r,ma):
 c=bpy.data.curves.new(name,'CURVE');c.dimensions='3D';c.resolution_u=16;c.bevel_depth=r;c.bevel_resolution=4
 s=c.splines.new('POLY');s.points.add(len(pts)-1)
 for p,co in zip(s.points,pts):p.co=(*co,1)
 o=bpy.data.objects.new(name,c);bpy.context.collection.objects.link(o);o.data.materials.append(ma);return o
def txt(name,body,loc,size,ma,rot=(0,0,0)):
 c=bpy.data.curves.new(name,'FONT');c.body=body;c.align_x='CENTER';c.align_y='CENTER';c.size=size;c.extrude=.0005
 o=bpy.data.objects.new(name,c);bpy.context.collection.objects.link(o);o.location=loc;o.rotation_euler=rot;o.data.materials.append(ma);return o
# Units: 1 Blender unit = 100 mm. 440 x 320 mm base, provisional.
box('Fond de mallette',(0,0,.60),(4.40,3.20,1.20),black,.13)
box('Rebord de coffre',(0,0,1.18),(4.46,3.25,.18),rim,.08)
box('Panneau superieur amovible',(0,0,1.25),(4.12,2.88,.085),panel,.10)
# visible front hardware
for x in [-1.52,1.52]:
 box('Fermoir',(x,-1.64,.95),(.45,.16,.37),blue,.04)
 box('Loquet bleu',(x,-1.73,.95),(.34,.08,.23),blue,.04)
tube('Poignee de transport',[(-.57,-1.68,.64),(-.57,-1.96,.64),(-.44,-2.05,.64),(.44,-2.05,.64),(.57,-1.96,.64),(.57,-1.68,.64)],.10,blue)
# molded reinforcing ribs and blue side accents
for x in [-2.19,2.19]:
 for y in [-1.37,1.37]:
  box('Renfort angle',(x,y,.57),(.14,.20,.83),black,.035)
for x in [-.89,.89]:
 box('Nervure frontale',(x,-1.61,.44),(.10,.10,.65),rim,.025)
# lid fixed open 90 deg: rear y=1.63, visible face y=1.43
box('Coque du couvercle ouvert',(0,1.64,2.65),(4.46,.36,2.88),black,.12)
box('Panneau interieur couvercle',(0,1.43,2.65),(4.18,.08,2.62),rim,.07)
for x in [-1.55,1.55]:
 cyl('Charniere',(x,1.60,1.30),.11,.48,metal,'x')
# screen / faceplate
box('Platine IHM',(-.73,-.05,1.314),(1.54,1.42,.09),rubber,.08)
box('Cadre TFT',(-.73,-.05,1.37),(.92,.69,.07),black,.035)
box('Dalle TFT 2.8 pouces',(-.73,-.05,1.41),(.68,.51,.025),darkblue,.025)
txt('TFT titre','BANC',(-.73,.09,1.43),.075,screenink)
txt('TFT statut','ATTENTE',(-.73,-.04,1.43),.050,white)
txt('TFT mesure','0.0 mbar',(-.73,-.17,1.43),.065,screenink)
txt('Titre facade','BANC DE MANOMETRES',(0,1.03,1.30),.15,white)
txt('Sous-titre','Interface de commande',(0,.82,1.30),.08,white)
# exact six buttons (four navigation, OK, STOP).
for x,y,label,m in [(0.73,.38,'UP',rubber),(.34,-.03,'<',rubber),(.73,-.03,'OK',green),(1.12,-.03,'>',rubber),(.73,-.44,'DOWN',rubber),(1.59,-.44,'STOP',red)]:
 cyl('Embase '+label,(x,y,1.34),.15,.10,metal)
 cyl('Bouton '+label,(x,y,1.43),.12,.13,m)
 txt('Legende '+label,label,(x,y-.22,1.31),.075,white)
for x in [-1.87,1.87]:
 for y in [-1.28,1.28]:cyl('Vis du panneau',(x,y,1.31),.052,.02,metal)
# side left quick fittings. not connected to one another.
for y,name in [(-.6,'QR1'),(.42,'QR2')]:
 cyl('Embase pneumatique '+name,(-2.20,y,.72),.16,.11,metal,'x',6)
 cyl('Coupleur rapide '+name,(-2.34,y,.72),.12,.24,brass,'x')
 cyl('Bague '+name,(-2.48,y,.72),.15,.10,metal,'x')
 cyl('Orifice '+name,(-2.535,y,.72),.075,.012,rubber,'x')
 txt('Etiquette '+name,name,(-2.245,y,.98),.085,white,(pi/2,0,-pi/2))
# right IEC + network modular sockets, represent geometry rather than certified components
for y,d,n in [(-.57,(.07,.59,.39),'Entree secteur IEC C14'),(.52,(.07,.40,.34),'Connecteur RJ45')]:
 box(n+' platine',(2.22,y,.73),d,metal,.03)
 box(n+' logement',(2.27,y,.73),(.05,d[1]*.70,d[2]*.74),rubber,.02)
txt('Label secteur','IEC C14',(2.25,-.57,.99),.085,white,(pi/2,0,pi/2))
txt('Label Ethernet','RJ45',(2.25,.52,.99),.085,white,(pi/2,0,pi/2))
for y,z in [(-.69,.67),(-.45,.67),(-.57,.80)]:
 box('Broche IEC',(2.306,y,z),(.046,.035,.07),metal,.007)
for j in range(8):box('Contact RJ45',(2.30,.40+j*.033,.79),(.03,.014,.025),brass,.004)
# storage lid: manifold upper left, fittings capped; 2 coils independent, cables right.
box('Support extractible du distributeur',(-1.04,1.34,3.66),(1.85,.13,.43),rubber,.06)
box('Distributeur mobile',(-1.04,1.20,3.66),(1.86,.22,.24),metal,.035)
for x in [-1.85,-1.62,-1.39,-1.16,-.93,-.70,-.47,-.24]:
 cyl('Raccord distributeur',(x,1.04,3.66),.075,.18,brass,'y')
 cyl('Bague raccord',(x,.94,3.66),.09,.075,metal,'y')
 cyl('Ouverture raccord',(x,.897,3.66),.044,.009,rubber,'y')
txt('Titre distributeur','DISTRIBUTEUR AMOVIBLE',(-1.04,1.373,3.99),.095,white,(pi/2,0,0))
def coil(cx,cz,rx,rz,turns,ma,name,r=.035):
 pts=[]
 for i in range(240):
  t=i/239; a=t*2*pi*turns
  pts.append((cx+rx*cos(a)*(1-.18*t),1.25-.10*t,cz+rz*sin(a)*(1-.18*t)))
 tube(name,pts,r,ma)
 for co in [pts[0],pts[-1]]:
  x,y,z=co;cyl(name+' embout',(x,y-.06,z),r*1.65,.13,metal,'y')
 return pts
coil(-1.30,2.82,.48,.42,3.05,blue,'Tuyau pneumatique 1',.039)
coil(-.86,1.94,.48,.38,3.1,teal,'Tuyau pneumatique 2',.039)
txt('Titre tuyaux','2 TUYAUX PNEUMATIQUES',(-1.15,1.373,1.49),.088,white,(pi/2,0,0))
coil(1.05,3.25,.72,.44,2.8,rubber,'Cable Ethernet',.033)
box('Fiche RJ45 cable',(1.72,1.13,3.45),(.16,.18,.13),metal,.02)
coil(1.05,2.13,.72,.43,2.7,rubber,'Cable alimentation',.047)
box('Connecteur secteur cable',(1.70,1.13,2.35),(.22,.20,.16),rubber,.03)
for z in [3.25,2.13]:
 box('Sangle maintien',(1.05,1.08,z),(.17,.06,.80),rim,.025)
txt('Titre cable RJ45','CABLE RESEAU',(1.05,1.373,3.92),.09,white,(pi/2,0,0))
txt('Titre cable alim','CABLE SECTEUR',(1.05,1.373,1.49),.09,white,(pi/2,0,0))
# floor / lighting
ground=mat('Fond studio',(.74,.78,.81),0,.75)
box('Sol studio',(0,0,-.12),(200,200,.2),ground,0)
def area(name,loc,power,size):
 bpy.ops.object.light_add(type='AREA',location=loc);o=bpy.context.object;o.name=name;o.data.energy=power;o.data.shape='DISK';o.data.size=size;o.rotation_euler=(Vector((0,0,1.8))-o.location).to_track_quat('-Z','Y').to_euler()
area('Softbox gauche',(-5,-5,9),1800,6);area('Softbox droite',(6,-2,7),1400,6);area('Lumiere arriere',(0,6,8),1600,5)
world=bpy.context.scene.world;world.use_nodes=True;world.node_tree.nodes['Background'].inputs[0].default_value=(.55,.62,.7,1);world.node_tree.nodes['Background'].inputs[1].default_value=.45
scene=bpy.context.scene;scene.render.engine='CYCLES';scene.cycles.samples=24;scene.cycles.use_denoising=False
scene.render.resolution_x=1200;scene.render.resolution_y=960;scene.render.resolution_percentage=100
scene.view_settings.view_transform='AgX'
bpy.ops.object.camera_add();cam=bpy.context.object;scene.camera=cam;cam.data.type='ORTHO';cam.data.ortho_scale=7.6
def camera(loc):
 cam.location=loc;cam.rotation_euler=(Vector((0,0,2.03))-cam.location).to_track_quat('-Z','Y').to_euler()
camera((-7,-10,7.4));scene.render.image_settings.file_format='PNG';scene.render.filepath=str(out/'Mallette_vue_pneumatique.png')
# Save editable concept with selected root state, cameras and component names.
bpy.ops.object.select_all(action='DESELECT')
bpy.ops.wm.save_as_mainfile(filepath=str(out/'Mallette_banc_manometres.blend'))
bpy.ops.render.render(write_still=True)
camera((7,-10,7.4));scene.render.filepath=str(out/'Mallette_vue_electrique.png');bpy.ops.render.render(write_still=True)
