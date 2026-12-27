"""Rapports PDF des cycles physiques finalises, sans action sur le banc."""
import csv
import json
import io
import math
import re
from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from communication.lecture_acquisition import lire_acquisition, resume_acquisition, nombre
from gestion.synthese_releves import synthese

L, H = A4
M = 42
BLEU = "#10283c"
CYAN = "#007d96"
TEXTE = "#173044"
GRIS = "#5f7180"
LIGNE = "#dce5eb"
FOND = "#f3f7fa"
COULEURS = ["#19805a", "#007fba", "#b97600", "#8053b9"]
LIMITE = 100000


def fmt(v, n=2, unite=""):
    return f"{v:.{n}f}{unite}" if type(v) in (float,int) and math.isfinite(v) else "—"


def txt(c, x, y, s, taille=10, gras=False, couleur=TEXTE, largeur=None):
    s = str(s if s is not None else "—")
    s = " ".join(s.split())
    police = "Helvetica-Bold" if gras else "Helvetica"
    if largeur is not None and c.stringWidth(s, police, taille) > largeur:
        while s and c.stringWidth(s+"...", police, taille) > largeur:
            s=s[:-1]
        s+="..."
    c.setFont(police, taille)
    c.setFillColor(HexColor(couleur))
    c.drawString(x,y,s)


def droite(c,x,y,s,taille=9,gras=False,couleur=TEXTE):
    c.setFont("Helvetica-Bold" if gras else "Helvetica",taille)
    c.setFillColor(HexColor(couleur))
    c.drawRightString(x,y,str(s))


def ligne(c,x1,y1,x2,y2,couleur=LIGNE,ep=0.6):
    c.setStrokeColor(HexColor(couleur))
    c.setLineWidth(ep)
    c.line(x1,y1,x2,y2)


def entete(c,titre,sous_titre):
    c.setFillColor(HexColor(BLEU))
    c.rect(0,H-82,L,82,fill=1,stroke=0)
    txt(c,M,H-30,"BANC DE VÉRIFICATION DES MANOMÈTRES",10,True,"#addde9")
    txt(c,M,H-52,titre,19,True,"#ffffff")
    txt(c,M,H-69,sous_titre,9,False,"#dbe9f0",L-2*M)


def pied(c,numero,identifiant,total=3):
    ligne(c,M,42,L-M,42)
    txt(c,M,27,identifiant,8,False,GRIS,L-2*M-60)
    droite(c,L-M,27,f"{numero} / {total}",8,False,GRIS)


def titre_section(c,y,titre):
    txt(c,M,y,titre,12,True,BLEU)
    ligne(c,M,y-8,L-M,y-8)


def carte(c,x,y,w,label,valeur):
    c.setFillColor(HexColor(FOND))
    c.roundRect(x,y,w,42,5,fill=1,stroke=0)
    txt(c,x+9,y+26,label,8,False,GRIS,w-18)
    txt(c,x+9,y+10,valeur,10,True,TEXTE,w-18)


def temps(p):
    t=nombre(p.get("t"))
    return t if t is not None and t>=0 else None


def val(p,cle):
    return nombre(p.get(cle))


def reduire_segment(seg, maximum=1500):
    # Conserver les extremums par bloc et les points de bord.
    # Les statistiques restent calculees sur les donnees completes.
    if len(seg)<=maximum:
        return seg
    pas=math.ceil(len(seg)/(maximum//4))
    res=[]
    for i in range(0,len(seg),pas):
        b=seg[i:i+pas]
        idx=sorted({0,len(b)-1,min(range(len(b)),key=lambda j:b[j][1]),max(range(len(b)),key=lambda j:b[j][1])})
        res.extend(b[j] for j in idx)
    return res


def segments(points,cle):
    seg=[]
    for p in points:
        t=temps(p);v=val(p,cle)
        if t is None or v is None or (seg and (t<seg[-1][0] or t-seg[-1][0]>2.5)):
            if seg:
                yield seg
                seg=[]
        if t is not None and v is not None:
            seg.append((t,v))
    if seg:
        yield seg


def axes(c,x,y,w,h,tmax,ymin,ymax,labels,unite):
    tmax=max(tmax,1e-3)
    def px(t):
        return x+w*t/tmax
    def py(v):
        return y+h*(v-ymin)/(ymax-ymin)
    c.setFillColor(HexColor(FOND));c.rect(x,y,w,h,fill=1,stroke=0)
    for i in range(6):
        xx=x+w*i/5
        ligne(c,xx,y,xx,y+h)
        s=f"{tmax*i/5:.1f}"
        c.setFont("Helvetica",8);c.setFillColor(HexColor(GRIS));c.drawCentredString(xx,y-13,s)
    for v,lab in labels:
        yy=py(v)
        ligne(c,x,yy,x+w,yy)
        droite(c,x-7,yy-3,lab,8,False,GRIS)
    ligne(c,x,y,x+w,y,GRIS)
    ligne(c,x,y,x,y+h,GRIS)
    txt(c,x,y+h+9,unite,8,False,GRIS)
    droite(c,x+w,y-26,"Temps (s)",8,False,GRIS)
    return px,py


def graphique_paliers_pdf(c,intervalles,px,py,y,h):
    prev=None
    for s in intervalles:
        x1,x2=px(s["debut_s"]),px(s["fin_s"])
        w=max(0,x2-x1)
        couleur=("#c8e8ed" if s["palier"] and s["palier"]%2 else "#d7dcf3") if s["type"]=="PALIER" else "#eee0c7" if s["type"]=="PURGE" else "#e2e5e9"
        c.setFillColor(HexColor(couleur))
        c.rect(x1,y+h-13,w,13,fill=1,stroke=0)
        if w>=16:
            lib="P"+str(s["palier"]) if s["type"]=="PALIER" else ("Purge" if w>30 and s["type"]=="PURGE" else "?")
            c.setFont("Helvetica-Bold",7);c.setFillColor(HexColor(TEXTE));c.drawCentredString(x1+w/2,y+h-9,lib)
        c.setDash(2,2);ligne(c,x1,y,x1,y+h,GRIS,.7);c.setDash()
        v=s["consigne_mbar"]
        if s["type"]=="PALIER" and v is not None:
            ligne(c,x1,py(v),x2,py(v),COULEURS[3],1)
            if prev is not None and abs(prev["fin_s"]-s["debut_s"])<.001:
                ligne(c,x1,py(prev["consigne_mbar"]),x1,py(v),COULEURS[3],1)
            prev=s
        else:prev=None


def courbes_pression(c,points,duree,consigne,x,y,w,h,series=None,intervalles=None):
    series=series or [("Honeywell","h",COULEURS[0]),("MPX2050DP","m",COULEURS[1]),("Moyenne","p",COULEURS[2])]
    valeurs=[val(p,k) for p in points for _,k,_ in series if temps(p) is not None and val(p,k) is not None]
    if intervalles:
        valeurs.extend(v['consigne_mbar'] for v in intervalles if v['type']=='PALIER' and v['consigne_mbar'] is not None)
    if consigne is not None:
        valeurs.append(consigne)
    if not valeurs:
        txt(c,x,y+h/2,"Aucune valeur de pression disponible.",10,False,GRIS)
        return
    bas,haut=min(valeurs),max(valeurs)
    # Minimum 1 mbar visible, pour ne pas exagerer la resolution de mesure.
    ecart=max(haut-bas,1)
    milieu=(bas+haut)/2
    ymin,ymax=milieu-ecart*.62,milieu+ecart*.62
    px,py=axes(c,x,y,w,h,duree,ymin,ymax,
               [(ymin+(ymax-ymin)*i/4,f"{ymin+(ymax-ymin)*i/4:.2f}") for i in range(5)],"mbar")
    c.saveState()
    clip=c.beginPath();clip.rect(x,y,w,h);c.clipPath(clip,stroke=0,fill=0)
    for nom,cle,couleur in series:
        c.setStrokeColor(HexColor(couleur));c.setFillColor(HexColor(couleur));c.setLineWidth(1)
        for seg in segments(points,cle):
            seg=reduire_segment(seg)
            if len(seg)==1:
                c.circle(px(seg[0][0]),py(seg[0][1]),1.2,fill=1,stroke=0)
            else:
                chemin=c.beginPath();chemin.moveTo(px(seg[0][0]),py(seg[0][1]))
                for t,v in seg[1:]:
                    chemin.lineTo(px(t),py(v))
                c.drawPath(chemin,stroke=1,fill=0)
    if intervalles:graphique_paliers_pdf(c,intervalles,px,py,y,h)
    if consigne is not None:
        c.setDash(4,3);ligne(c,x,py(consigne),x+w,py(consigne),COULEURS[3],1);c.setDash()
    c.restoreState()
    legendes=series+([("Consigne",None,COULEURS[3])] if consigne is not None or any(v["type"]=="PALIER" for v in (intervalles or [])) else [])
    xx=x
    for nom,_,couleur in legendes:
        ligne(c,xx,y+h+25,xx+14,y+h+25,couleur,2)
        txt(c,xx+19,y+h+22,nom,8)
        xx+=c.stringWidth(nom,"Helvetica",8)+39


def points_discrets(c,points,cle,px,py,couleur,minimum,maximum):
    # Grouper a la resolution du PDF, sans interpoler les valeurs manquantes.
    vus=set()
    c.setFillColor(HexColor(couleur))
    for p in points:
        t=temps(p);v=val(p,cle)
        if t is None or v is None or not minimum<=v<=maximum:
            continue
        if cle.startswith("ev") and v not in (0,1):
            continue
        xx,yy=px(t),py(v)
        bin=(round(xx),round(yy))
        if bin in vus:
            continue
        vus.add(bin)
        c.circle(xx,yy,1.8,stroke=0,fill=1)
    return bool(vus)


def rapport_commande(c,points,duree):
    titre_section(c,730,"Rapport cyclique de la pompe")
    txt(c,M,700,"PWM demandé par la régulation — observations à environ 1 Hz.",9)
    px,py=axes(c,97,510,L-97-M,150,duree,0,100,[(i,f"{i} %") for i in (0,25,50,75,100)],"PWM")
    if not points_discrets(c,points,"pwm",px,py,COULEURS[2],0,100):
        txt(c,120,580,"PWM indisponible.",10,False,GRIS)
    titre_section(c,451,"Commandes des électrovannes")
    txt(c,M,421,"ON : commande appliquée ; OFF : commande coupée, selon l'ATmega.",9)
    x,y,w,h=97,145,L-97-M,232
    tmax=max(duree,1e-3)
    px=lambda t:x+t/tmax*w
    c.setFillColor(HexColor(FOND));c.rect(x,y,w,h,fill=1,stroke=0)
    for i in range(6):
        xx=x+w*i/5;ligne(c,xx,y,xx,y+h)
        c.setFont("Helvetica",8);c.setFillColor(HexColor(GRIS));c.drawCentredString(xx,y-13,f"{tmax*i/5:.1f}")
    droite(c,x+w,y-26,"Temps (s)",8,False,GRIS)
    for i,(cle,couleur) in enumerate(zip(("ev1","ev2","ev3"),COULEURS)):
        yy=y+h-45-i*75
        txt(c,M,yy-10,f"EV{i+1}",10,True,couleur)
        droite(c,x-7,yy-3,"ON",8,False,GRIS);ligne(c,x,yy,x+w,yy)
        droite(c,x-7,yy-31,"OFF",8,False,GRIS);ligne(c,x,yy-28,x+w,yy-28)
        if not points_discrets(c,points,cle,px,lambda v,yy=yy:yy-28*(1-v),couleur,0,1):
            txt(c,x+15,yy-17,"Indisponible",8,False,GRIS)
    txt(c,M,83,"La commande PWM n'est pas une mesure électrique du signal.",9,False,GRIS)
    txt(c,M,68,"L'état mécanique des électrovannes n'est pas mesuré.",9,False,GRIS)


def lire_instruments_csv(premier,op):
    if not premier or premier.get("id_operation")!=op:
        return None
    try:
        a=json.loads(premier.get("instruments_json") or "")
        v=a["selection"]
        if a["id_operation"]!=op or v["etat"]!="ASSOCIE" or not 1<=len(v["tests"])<=7:
            return None
        ids=[v["reference"],*v["tests"]]
        if len(set(ids))!=len(ids) or set(ids)!=set(v["fiches"]):
            return None
        for i,k in enumerate(ids):
            f=v["fiches"][k]
            if f["id"]!=k or f["type"]!=("REFERENCE" if i==0 else "TEST"):
                return None
        return a
    except (ValueError,TypeError,KeyError):
        return None

def pages_instruments(c,a,identifiant,total):
    v=a["selection"]; ids=[v["reference"],*v["tests"]]
    for debut in range(0,len(ids),4):
        c.showPage()
        entete(c,"Instruments associés","Fiches figées à la demande de départ — "+a["date_capture"])
        txt(c,M,730,"Sélection n° "+str(v["revision"])+"  |  Origine de la commande : "+a["source"],10,True)
        for i,k in enumerate(ids[debut:debut+4]):
            f=v["fiches"][k];y=700-i*147
            c.setFillColor(HexColor(FOND));c.roundRect(M,y-127,L-2*M,132,5,fill=1,stroke=0)
            txt(c,M+10,y-12,k+" — "+("Référence externe" if k==v["reference"] else "Manomètre à vérifier"),11,True)
            txt(c,M+10,y-31,"Fabricant / modèle : "+(" / ".join([f.get("fabricant") or "—",f.get("modele") or "—"])),9,largeur=L-2*M-20)
            txt(c,M+10,y-48,"N° de série : "+(f.get("serie") or "—")+"  |  Révision : "+str(f.get("revision")),9,largeur=L-2*M-20)
            txt(c,M+10,y-65,"Plage : "+fmt(f.get("min_mbar"))+" à "+fmt(f.get("max_mbar"),2," mbar"),9)
            txt(c,M+10,y-82,"Résolution : "+fmt(f.get("resolution_mbar"),3," mbar")+"  |  Tolérance : "+fmt(f.get("tolerance_mbar"),3," mbar"),9)
            txt(c,M+10,y-99,"Étalonnage : "+(f.get("date_etalonnage") or "Non renseigné")+"  |  Validité : "+(f.get("validite_etalonnage") or "Non renseignée"),9)
            txt(c,M+10,y-116,"Certificat : "+(f.get("certificat") or "Non renseigné"),9,largeur=L-2*M-20)
        txt(c,M,73,"Lectures externes : saisies manuelles présentées séparément, si enregistrées.",9,True)
        txt(c,M,58,"Les dates et caractéristiques proviennent de la fiche du registre.",8,False,GRIS)
        pied(c,4+debut//4,identifiant,total)

def fmt_releve(v, signe=False):
    # Le verdict est celui du calcul exact, pas celui des valeurs arrondies a l'ecran.
    if type(v) not in (int,float) or not math.isfinite(v):return "—"
    return format(v,"+.6g" if signe else ".6g")

def pages_releves(c,s,identifiant,numero,total):
    if not s.get("paliers"):return
    c.showPage()
    entete(c,"Synthèse des relevés","Lectures manuelles — comparaison individuelle à la tolérance")
    titre_section(c,730,"Couverture de l'essai")
    txt(c,M,702,f"{s['nombre_releves']} / {s['nombre_attendus']} paliers relevés",13,True)
    txt(c,M,682,f"{s['nombre_absents']} non relevé(s)  |  {s['nombre_illisibles']} illisible(s) ou incohérent(s)",10)
    titre_section(c,645,"Résultats par manomètre")
    # Tables à largeur fixe : les chiffres sont lisibles sur A4 même à 7 instruments.
    colonnes=[("Instrument",77),("Relevés",49),("Max |e|",62),("Palier",40),("Tol.",56),
              ("Dans",44),("Hors",44),("Plage",44),("N/E",42),("Abs.",37),("Ill.",32)]
    # Largeur utile = 511 pt ; ajustement proportionnel.
    facteur=(L-2*M)/sum(w for _,w in colonnes)
    largeurs=[w*facteur for _,w in colonnes]
    x=M
    for (lib,_),w in zip(colonnes,largeurs):
        txt(c,x+3,618,lib,8,True,largeur=w-5);x+=w
    ligne(c,M,609,L-M,609)
    for i,z in enumerate(s["instruments"]):
        yy=592-i*25
        if i%2==0:
            c.setFillColor(HexColor(FOND));c.rect(M,yy-7,L-2*M,24,fill=1,stroke=0)
        valeurs=[z["instrument"],f"{z['releves']}/{z['attendus']}",fmt_releve(z["max_abs_mbar"]),
                 z["palier_max"] or "—",fmt_releve(z["tolerance_mbar"]),
                 z["DANS_TOLERANCE"],z["HORS_TOLERANCE"],z["HORS_PLAGE"],z["NON_EVALUE"],z["absents"],z["illisibles"]]
        x=M
        for j,(v,w) in enumerate(zip(valeurs,largeurs)):
            txt(c,x+3,yy,v,8,j==0,largeur=w-5);x+=w
    y=592-len(s["instruments"])*25-12
    txt(c,M,y,"Max |e| : erreur absolue maximale sur les relevés exploitables (mbar).",9)
    txt(c,M,y-16,"Palier : première occurrence du maximum. Tol. : tolérance déclarée (mbar).",9)
    txt(c,M,y-32,"Dans / Hors : nombre de comparaisons dans / hors tolérance.",9)
    txt(c,M,y-48,"Plage : hors plage d'un instrument ; N/E : tolérance absente ou non évaluée.",9)
    txt(c,M,y-64,"Abs. : non relevé ; Ill. : illisible ou incohérent, exclu des calculs.",9)
    titre_section(c,225,"Interprétation")
    for j,t in enumerate([
        "Erreur = lecture du manomètre testé − lecture du manomètre de référence.",
        "Le maximum inclut les lectures hors plage, identifiées séparément.",
        "Les valeurs affichées sont arrondies à six chiffres significatifs.",
        "Les comparaisons utilisent les valeurs enregistrées non arrondies pour l'affichage.",
        "Incertitude et règle de décision non validées : conformité NON ÉVALUÉE."
    ]):txt(c,M,197-j*18,t,9,j==4)
    pied(c,numero,identifiant,total)
    numero+=1

    noms={"DANS_TOLERANCE":"Dans tolérance","HORS_TOLERANCE":"Hors tolérance",
          "HORS_PLAGE":"Hors plage","NON_EVALUE":"Non évalué"}
    for debut in range(0,len(s["paliers"]),3):
        c.showPage()
        entete(c,"Relevés par palier","Pressions et erreurs en mbar — lectures externes saisies sur le Web")
        for idx,p in enumerate(s["paliers"][debut:debut+3]):
            y=730-idx*211
            titre_section(c,y,f"Palier {p['palier']}  |  Consigne : {fmt_releve(p['consigne_mbar'])} mbar")
            d=p["releve"]
            if d is None:
                txt(c,M,y-32,"NON RELEVÉ" if p["etat_releve"]=="ABSENT" else "RELEVÉ ILLISIBLE OU INCOHÉRENT — NON EXPLOITÉ",11,True,GRIS)
                continue
            txt(c,M,y-27,f"Référence {d['reference']} : {fmt_releve(d['lecture_reference_mbar'])} mbar   |   Banc : {fmt_releve(d['pression_banc_mbar'])} mbar",10,True)
            txt(c,M,y-41,"Saisie Web : "+d["date_capture"],8,False,GRIS)
            xs=[M,M+96,M+196,M+294,M+385]
            ws=[90,94,92,85,L-M-xs[-1]]
            for x,w,lib in zip(xs,ws,("Instrument","Lecture","Erreur signée","Tolérance","Comparaison")):
                txt(c,x+3,y-59,lib,8,True,largeur=w-5)
            ligne(c,M,y-65,L-M,y-65)
            for j,l in enumerate(d["comparaisons"]):
                yy=y-77-j*16
                if j%2==0:
                    c.setFillColor(HexColor(FOND));c.rect(M,yy-5,L-2*M,16,fill=1,stroke=0)
                valeurs=[l["instrument"],fmt_releve(l["lecture_mbar"]),fmt_releve(l["erreur_mbar"],True),
                         fmt_releve(l["tolerance_mbar"]),noms[l["resultat"]]]
                for k,(x,w,v) in enumerate(zip(xs,ws,valeurs)):
                    couleur=("#19805a" if l["resultat"]=="DANS_TOLERANCE" else "#a44223") if k==4 else TEXTE
                    txt(c,x+3,yy,v,8,k==4,couleur,largeur=w-5)
        txt(c,M,62,"Comparaison indicative : aucune déclaration de conformité métrologique.",8,False,GRIS)
        pied(c,numero,identifiant,total);numero+=1


def generer_pdf_cycle(chemin,identifiant):
    chemin=Path(chemin)
    motif=r"ACQ-CYCLE-(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})_(MANO-(?:\d{3}|INCONNU))_([0-9A-F]{8})"
    idm=re.fullmatch(motif,identifiant)
    if not idm or chemin.name!="REEL_CYCLE_"+identifiant[len("ACQ-CYCLE-"):] + ".csv":
        raise ValueError("Identifiant de cycle invalide")
    points,date,consigne=lire_acquisition(chemin,limite=LIMITE)
    r=resume_acquisition(chemin)
    if r.get("type_cycle") not in ("REGULATION","ETANCHEITE","MULTIPALIERS") or r.get("id_operation")!=idm[3]:
        raise ValueError("Métadonnées du cycle incohérentes")
    duree=max(r["duree"],max((temps(p) or 0 for p in points),default=0))
    multi=r["type_cycle"]=="MULTIPALIERS"
    mode="Régulation physique" if r["type_cycle"]=="REGULATION" else "Test d'étanchéité physique"
    if multi:mode={"AUTO":"Multipaliers automatique","MANUEL":"Multipaliers manuel"}.get(r.get("mode_multipaliers"),"Multipaliers — mode inconnu")
    fin=None;premier=None
    with chemin.open(encoding="utf-8",newline="") as f:
        for row in csv.DictReader(f):
            if premier is None: premier=row
            if row.get("type_ligne")=="EVENEMENT" and row.get("evenement")=="FIN":
                fin=row
    a=lire_instruments_csv(premier,idm[3])
    nb_instruments=math.ceil((1+len(a["selection"]["tests"]))/4) if a else 0
    sr=synthese(a)
    nb_releves=1+math.ceil(len(sr["paliers"])/3) if sr["paliers"] else 0
    total=3+nb_instruments+nb_releves
    buf=io.BytesIO()
    c=canvas.Canvas(buf,pagesize=A4,pageCompression=1)
    c.setTitle("Rapport de cycle - "+idm[2]);c.setAuthor("Banc de manomètres")
    entete(c,mode,"Rapport d'essai — données enregistrées")
    titre_section(c,730,"Identification")
    gap=10;w=(L-2*M-gap)/2
    elements=[("Premier test associé" if a else "Repère de fichier (non associé)",idm[2]),("Date / heure",date or "—"),("Paliers validés",str(r.get("paliers_valides") if r.get("paliers_valides") is not None else "—")+" / "+str(r.get("nombre_paliers") if r.get("nombre_paliers") is not None else "—")) if multi else ("Consigne",fmt(consigne,2," mbar")),
              ("Branche",fmt(r.get("branche_mbar"),0," mbar")),("Durée observée",fmt(duree,1," s")),
              ("Statut du cycle",r.get("issue_cycle") or "FIN NON CONFIRMEE"),
              ("Défaut",r.get("defaut") or "Non signalé"),("Fréquence nominale","1 Hz")]
    for i,(label,valeur) in enumerate(elements):
        carte(c,M+(i%2)*(w+gap),665-(i//2)*48,w,label,valeur)
    titre_section(c,499,"Statistiques des mesures")
    titres=["Grandeur","Valides","Invalides","Min.","Max.","Moy."]
    xs=[M+6, M+178,M+245,M+310,M+380,M+450]
    for x,s in zip(xs,titres):txt(c,x,474,s,9,True)
    ligne(c,M,465,L-M,465)
    for i,(lib,cle) in enumerate((("Honeywell (mbar)","honeywell"),("MPX2050DP (mbar)","mpx"),("Moyenne (mbar)","moyenne"),("Écart capteurs (mbar)","ecart"))):
        st=r[cle]; yy=449-i*20
        txt(c,xs[0],yy,lib,9)
        for x,s in zip(xs[1:],[st["valides"],st["invalides"],fmt(st["min"]),fmt(st["max"]),fmt(st["moy"])]):
            txt(c,x,yy,s,9)
        ligne(c,M,yy-6,L-M,yy-6)
    txt(c,M,365,f"Échantillons : {r['nombre']}   |   Honeywell : {'étalonné (indiqué)' if r['honeywell_etalonne'] else 'non étalonné / non confirmé'}",9)
    txt(c,M,350,f"MPX2050DP : {'étalonné (indiqué)' if r['mpx_etalonne'] else 'non étalonné / non confirmé'}",9)
    titre_section(c,324,"Évolution de la pression")
    courbes_pression(c,points,duree,None if multi else consigne,95,108,L-95-M,157,intervalles=r.get("segments_paliers") if multi else None)
    txt(c,M,66,"Conformité : NON ÉVALUÉE — la précision métrologique n'est pas validée par ce rapport.",9,True)
    pied(c,1,identifiant,total);c.showPage()
    entete(c,mode,"Commandes physiques enregistrées — "+idm[2])
    rapport_commande(c,points,duree)
    pied(c,2,identifiant,total);c.showPage()
    entete(c,mode,"Chronologie et résultat — "+idm[2])
    titre_section(c,730,"Phases observées")
    txt(c,M,701,"Temps (s)",9,True);txt(c,M+130,701,"Phase / événement",9,True)
    ligne(c,M,693,L-M,693)
    phases=[];precedent=None
    for p in points:
        ph=p.get("phase") or "INDISPONIBLE";t=temps(p)
        if t is not None and ph!=precedent:
            phases.append((t,ph));precedent=ph
    if multi:
        phases=[(v["debut_s"], "Palier "+str(v["palier"])+" : "+fmt(v["consigne_mbar"],2," mbar")+" | fin "+fmt(v["fin_s"],2," s") if v["type"]=="PALIER" else ("Purge" if v["type"]=="PURGE" else "État indisponible")) for v in r.get("segments_paliers",[])]
    limite=9 if r["type_cycle"]=="ETANCHEITE" else 22
    for i,(t,ph) in enumerate(phases[:limite]):
        yy=676-i*18;txt(c,M,yy,fmt(t,2),9);txt(c,M+130,yy,ph,9,False,TEXTE,L-2*M-130)
        ligne(c,M,yy-5,L-M,yy-5)
    yy=676-min(len(phases),limite)*18
    if len(phases)>limite:
        txt(c,M,yy,f"{len(phases)-limite} changements supplémentaires dans le CSV.",9,False,GRIS);yy-=19
    txt(c,M,yy,fmt(duree,2),9,True)
    txt(c,M+130,yy,"FIN — "+str(r.get("issue_cycle") or "NON CONFIRMEE")+((" / "+str(r.get("issue_multipaliers") or "NON CONFIRME")) if multi else ""),9,True)
    txt(c,M,yy-24,"Les phases sont observées dans les échantillons, sans horodatage exact des transitions.",8,False,GRIS)
    if r["type_cycle"]=="ETANCHEITE":
        titre_section(c,401,"Évolution de la perte de pression")
        perte_fin=nombre(fin.get("perte_etancheite_mbar")) if fin and r.get("issue_cycle")=="TERMINE" else None
        observations=[(temps(p),val(p,"perte")) for p in points if p.get("phase")=="ETANCHEITE" and temps(p) is not None and val(p,"perte") is not None]
        if perte_fin is not None:
            txt(c,M,372,"Perte finale communiquée : "+fmt(perte_fin,2," mbar"),10,True)
        elif observations:
            t,v=observations[-1];txt(c,M,372,"Dernière perte observée : "+fmt(v,2," mbar")+" à "+fmt(t,1," s"),10,True)
        else:
            txt(c,M,372,"Perte de pression indisponible.",10,True)
        courbes_pression(c,points,duree,None,95,145,L-95-M,165,[("Perte de pression","perte",COULEURS[1])])
        txt(c,M,92,"Aucun seuil d'acceptation appliqué : conformité d'étanchéité NON ÉVALUÉE.",9,True)
    else:
        txt(c,M,83,"Aucun critère de conformité automatique appliqué.",9,True)
    pied(c,3,identifiant,total)
    if a: pages_instruments(c,a,identifiant,total)
    if nb_releves: pages_releves(c,sr,identifiant,4+nb_instruments,total)
    c.save()
    return buf.getvalue()
