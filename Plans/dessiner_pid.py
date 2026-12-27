from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.colors import HexColor, white
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from pathlib import Path
import math
P=Path(__file__).parent
for n,f in [('Deja','DejaVuSans.ttf'),('DejaB','DejaVuSans-Bold.ttf')]:
 pdfmetrics.registerFont(TTFont(n,'/usr/share/fonts/truetype/dejavu/'+f))
c=canvas.Canvas(str(P/'PID_Banc_Manometres_V2_1.pdf'),pagesize=landscape(A3))
c.setTitle('Banc de vérification de manomètres — P&ID révisé')
c.setAuthor('Timothé Picard et Alex Crosnier')
navy='#163748'; ink='#20323D'; blue='#16768E'; orange='#B36C20'; gray='#687987'; pale='#E9F1F4'; linegray='#CAD6DC'; red='#A74936'
def text(x,y,s,size=9,bold=False,col=ink,align='left'):
 c.setFillColor(HexColor(col));c.setFont('DejaB' if bold else 'Deja',size)
 {'left':c.drawString,'center':c.drawCentredString,'right':c.drawRightString}[align](x*mm,y*mm,s)
def path(pts,col=ink,w=.65,dash=None):
 c.setStrokeColor(HexColor(col));c.setLineWidth(w*mm);c.setDash(dash or [])
 p=c.beginPath();p.moveTo(pts[0][0]*mm,pts[0][1]*mm)
 for x,y in pts[1:]: p.lineTo(x*mm,y*mm)
 c.drawPath(p);c.setDash([])
def rect(x,y,w,h,stroke=ink,fill=None,sw=.45):
 c.setStrokeColor(HexColor(stroke));c.setLineWidth(sw*mm)
 if fill:c.setFillColor(HexColor(fill))
 c.rect(x*mm,y*mm,w*mm,h*mm,stroke=1,fill=bool(fill))
def circle(x,y,r,stroke=ink,fill=None,sw=.5):
 c.setStrokeColor(HexColor(stroke));c.setLineWidth(sw*mm)
 if fill:c.setFillColor(HexColor(fill))
 c.circle(x*mm,y*mm,r*mm,stroke=1,fill=bool(fill))
def polygon(pts,stroke=ink,fill=None,sw=.45):
 c.setStrokeColor(HexColor(stroke));c.setLineWidth(sw*mm)
 if fill:c.setFillColor(HexColor(fill))
 p=c.beginPath();p.moveTo(pts[0][0]*mm,pts[0][1]*mm)
 for x,y in pts[1:]:p.lineTo(x*mm,y*mm)
 p.close();c.drawPath(p,stroke=1,fill=bool(fill))
def dot(x,y,col=blue):circle(x,y,1,col,col,.1)
def arrow(x,y,dx,dy,col=ink):
 norm=math.hypot(dx,dy);dx/=norm;dy/=norm
 polygon([(x,y),(x-3*dx+1.4*dy,y-3*dy-1.4*dx),(x-3*dx-1.4*dy,y-3*dy+1.4*dx)],col,col,.1)
def lab(x,y,tag,desc,desc2=None):
 text(x,y,tag,11,True,navy,'center');text(x,y-5,desc,8.5,False,ink,'center')
 if desc2:text(x,y-9.2,desc2,7.8,False,gray,'center')
def exhaust(x,y):
 path([(x,y),(x,y-5)],orange,.55);polygon([(x-3,y-5),(x+3,y-5),(x,y-10)],orange,None,.5)
def valve(x,y,tag,desc,graymode=False):
 col=gray if graymode else ink
 rect(x-9,y-5,18,10,col,'#FFFFFF')
 path([(x,y-5),(x,y+5)],col,.35)
 # two position cells: arrows for open cell; blocked ports for closed
 path([(x+4.5,y+3.5),(x+4.5,y-3.5)],col,.4);arrow(x+4.5,y-3.5,0,-1,col)
 for yy in [y+3,y-3]:
  path([(x-4.5,yy),(x-4.5,yy+(-1.5 if yy>y else 1.5))],col,.35)
  path([(x-6.3,yy+(-1.5 if yy>y else 1.5)),(x-2.7,yy+(-1.5 if yy>y else 1.5))],col,.35)
 # solenoid and spring
 rect(x-14,y-3,5,6,col,None,.4);path([(x-13.2,y-2.2),(x-9.8,y+2.2)],col,.35)
 path([(x+9,y),(x+10.2,y+2),(x+11.5,y-2),(x+12.8,y+2),(x+14,y)],col,.4)
 text(x+17,y+2,tag,10,True,col);text(x+17,y-3,desc,8,False,col)
# page
rect(7,7,406,283,navy,None,.55)
text(14,278,'BANC AUTOMATISÉ DE VÉRIFICATION DES MANOMÈTRES',19,True,navy)
text(14,268,'P&ID — circuit pneumatique révisé | plage de travail 0 à 300 mbar relatifs',12,False,gray)
text(405,278,'RÉVISION 02.1',12,True,blue,'right');text(405,268,'25 décembre 2026',9,False,gray,'right')
path([(14,262),(406,262)],linegray,.4)
# main compressed circuit
y=224
text(15,236,'AIR',9,True,gray)
path([(15,y),(34,y)],blue);arrow(32,y,1,0,blue)
polygon([(34,y),(43,y+9),(52,y),(43,y-9)],ink,'#FFFFFF')
path([(43,y-6),(43,y+6)],gray,.35,[2,2])
lab(43,249,'F1','Filtre aspiration')
path([(52,y),(67,y)],blue);circle(77,y,10,ink,'#FFFFFF');polygon([(71,y-5),(71,y+5),(83,y)],ink,None,.5)
lab(77,249,'P1','Pompe 12 V DC')
path([(87,y),(106,y)],blue);circle(114,y,7.5,ink,'#FFFFFF');polygon([(109,y-4.5),(109,y+4.5),(117,y)],ink,None,.5);path([(118,y-5),(118,y+5)],ink,.45)
lab(114,249,'CV1','Clapet anti-retour')
path([(121.5,y),(136,y)],blue)
rect(136,y-5,23,10,ink,pale);text(147.5,y-1.7,'MC0',10,True,navy,'center')
path([(159,y),(174,y)],blue)
rect(174,y-6,184,12,ink,pale)
text(266,y-1.5,'MC1  •  COLLECTEUR PRINCIPAL',12,True,navy,'center')
# safety at MC0
path([(147.5,y-5),(147.5,192)],blue)
rect(142.5,180,10,12,ink,'#FFFFFF');path([(147.5,190),(147.5,182)],ink,.45);arrow(147.5,182,0,-1)
path([(152.5,186),(155,189),(157,183),(159,189),(161,186)],ink,.4)
path([(147.5,180),(147.5,172)],orange);exhaust(147.5,172)
text(139,191,'VS1',10,True,navy,'right');text(139,186,'Soupape',8,False,ink,'right');text(139,182,'300 mbar nominal',8,False,ink,'right')
# tank, sensors
for x in [188,221,251,282,312,355]:dot(x,y-6)
path([(188,y-6),(188,195)],blue)
c.setStrokeColor(HexColor(ink));c.setFillColor(white);c.setLineWidth(.5*mm);c.roundRect(179*mm,159*mm,18*mm,36*mm,8*mm,stroke=1,fill=1)
path([(181,189),(195,189)],gray,.3);path([(181,165),(195,165)],gray,.3)
lab(188,151,'R1','Réservoir','Volume à confirmer')
for x,tag,desc in [(221,'PT1','Honeywell'),(251,'PT2','MPX2050DP')]:
 path([(x,y-6),(x,191)],blue);circle(x,183,8,ink,'#FFFFFF');text(x,181,'P',13,True,navy,'center');lab(x,169,tag,desc)
# purge branches
path([(282,y-6),(282,197),(286.5,197),(286.5,184)],blue)
valve(282,179,'EV2','2/2 NO')
path([(286.5,174),(286.5,160)],orange);exhaust(286.5,160)
text(286.5,144,'Purge rapide',9,True,orange,'center')
path([(312,y-6),(312,205),(339,205),(339,184)],blue)
# draw valve centers 334.5: labels to right, outlet routing
valve(334.5,179,'EV3','2/2 NO')
path([(339,174),(339,160)],orange)
rect(334,150,10,10,ink,'#FFFFFF');path([(336,157),(342,153)],ink,.4);path([(333,151),(345,160)],ink,.45);arrow(345,160,1,1)
path([(339,150),(339,138)],orange);exhaust(339,138)
text(351,155,'VR1',9,True,navy);text(351,150,'Réglage de débit',8,False,ink);text(339,122,'Purge fine',9,True,orange,'center')
# outside fittings on side
path([(358,y),(372,y)],blue)
path([(355,y-6),(355,205),(372,205)],blue)
for yy,tag in [(224,'QR1'),(205,'QR2')]:
 rect(372,yy-3,9,6,ink,'#FFFFFF');path([(374,yy-3),(374,yy+3)],ink,.45)
 text(384,yy+1,tag,10,True,navy);text(384,yy-4,'Raccord rapide',7.4,False,gray)
text(381,237,'SORTIES EXT.',9,True,gray,'center')
# no unused port geometry specified
# external distributor shown separate not fluid topology assumptions
rect(15,113,143,39,linegray,'#F6F9FA')
text(21,144,'MD1 — DISTRIBUTEUR AMOVIBLE',10,True,navy)
text(21,137,'8 raccords ; liaison par un tuyau rapide extérieur.',8.8)
text(21,130,'Liaison à une prise rapide du banc en utilisation.',8.8)
text(21,122,'Accessoire rangé dans le couvercle, non raccordé en stockage.',7.9,False,gray)
# EV1 reserved off circuit
rect(166,113,95,24,linegray,'#F6F9FA')
text(172,130,'EV1 — réserve',10,True,navy)
text(172,123,'Présente, sans raccordement pneumatique.',8.2)
text(172,117,'Hors circuit actif.',8,False,gray)
# notes and legend
path([(14,107),(406,107)],linegray,.4)
text(15,99,'REPÈRES ET FONCTIONS',11,True,navy)
rows=[('F1 / P1','Filtration / production de pression'),('CV1 / MC0','Anti-retour / dérivation vers VS1'),('VS1','Soupape : tarage nominal 300 mbar'),('MC1 / R1','Distribution / réserve d’air'),('PT1 / PT2','Deux voies de mesure'),('EV2 / EV3','Électrovannes 2/2 normalement ouvertes'),('VR1','Réglage du débit de la purge fine'),('QR1 / QR2 / MD1','Raccords extérieurs / distributeur')]
for i,(a,b) in enumerate(rows):
 yy=91-i*6.8
 if i%2==0:rect(14,yy-2.5,174,6.6,'#F6F9FA','#F6F9FA',.1)
 text(17,yy,a,8.2,True,navy);text(56,yy,b,8.2)
text(201,99,'ÉVOLUTION DE LA CONCEPTION',11,True,navy)
for i,s in enumerate(['• Suppression de MC2 et de VS2 (ancienne branche 200 mbar).','• EV1 conservée mais isolée de la tuyauterie.','• Les deux purges et le collecteur principal sont conservés.','• QR1 / QR2 sur MC1 : même pression dans les deux prises.']):
 text(201,91-i*7,s,8.8)
text(201,59,'POINTS À VALIDER AVANT MISE EN SERVICE',10,True,red)
text(201,51,'Références, volumes et dimensions des raccords à confirmer.',8.7)
text(201,44,'Tarage effectif, débit de décharge et pression admissible à vérifier.',8.7)
text(201,37,'Schéma de conception, non validé par des essais pneumatiques.',8.7)
# legend/cartouche
path([(14,29),(406,29)],linegray,.4)
path([(16,20),(29,20)],blue,.65);text(32,18.5,'Circuit sous pression',8)
path([(85,20),(98,20)],orange,.65);text(101,18.5,'Échappement',8)
text(167,20,'Projet multidisciplinaire 3BE | HELHa',8.5,True,navy)
text(167,14,'Timothé Picard – Alex Crosnier',8)
text(405,20,'A3 paysage',8.5,True,navy,'right')
text(405,14,'Plan de principe · 02.1 · 1/1',8,False,gray,'right')
c.showPage();c.save()
