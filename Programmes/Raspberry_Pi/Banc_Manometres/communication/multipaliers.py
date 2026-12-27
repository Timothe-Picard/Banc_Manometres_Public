"""Plan et suivi d'un seul cycle multipaliers. Pas d'acces UART."""
import math

def programme(paliers, mode, branche):
    if mode not in ("AUTO","MANUEL") or type(branche) is not int or branche not in (200,300):
        raise ValueError("MODE_OU_BRANCHE_INVALIDE")
    if not isinstance(paliers,list) or not 1<=len(paliers)<=20:
        raise ValueError("NOMBRE_PALIERS_1_A_20")
    res=[]
    for p in paliers:
        if not isinstance(p,dict) or set(p)!={"pression_mbar","duree_s"}:
            raise ValueError("PALIER_INVALIDE")
        c,d=p["pression_mbar"],p["duree_s"]
        if type(c) not in (int,float) or not math.isfinite(c) or not 0<=c<=branche:
            raise ValueError("PRESSION_PALIER_INVALIDE")
        if mode=="AUTO":
            if type(d) is not int or not 1<=d<=3600:
                raise ValueError("DUREE_PALIER_1_A_3600")
        elif d is not None:
            raise ValueError("DUREE_INTERDITE_EN_MANUEL")
        res.append({"pression_mbar":round(c*100)/100,"duree_s":d})
    return {"mode":mode,"paliers":res}

def verifier(p,branche):
    if not isinstance(p,dict) or set(p)!={"mode","paliers"}:
        raise ValueError("PROGRAMME_INVALIDE")
    v=programme(p["paliers"],p["mode"],branche)
    if v!=p:raise ValueError("PROGRAMME_NON_CANONIQUE")
    return v

def maximum(p):
    return max(v["pression_mbar"] for v in p["paliers"])

class Suivi:
    def __init__(self,p):
        self.plan=p
        self.index=0
        self.stable=None
        self.derniere=None
        self.valides=0
        self.fin=None
        self.transition=False

    def observer(self,e,t):
        if e["consigne_mbar"]!=self.plan["paliers"][self.index]["pression_mbar"]:
            raise ValueError("CONSIGNE_MULTIPALIERS_INCOHERENTE")
        if self.derniere is not None and t-self.derniere>2.5:
            self.stable=None
        self.derniere=t
        p=e.get("pression_mbar")
        if (self.fin is None and not self.transition and e["etat"]=="MAINTIEN" and
            e.get("mesure_valide") is True and p is not None and
            abs(p-e["consigne_mbar"])<=2):
            if self.stable is None:self.stable=t
        else:self.stable=None
        if e["etat"]=="DEFAUT":self.fin="DEFAUT"
        elif not e["actif"] and self.fin is None:self.fin="FIN_NON_CONFIRMEE"

    def pret(self,t):
        if self.fin is not None or self.transition or self.stable is None or self.derniere is None:
            return False
        return 0<=t-self.derniere<=2.5

    def auto(self,t):
        return self.plan["mode"]=="AUTO" and self.pret(t) and t-self.stable>=self.plan["paliers"][self.index]["duree_s"]

    def vue(self,t):
        duree=self.plan["paliers"][self.index]["duree_s"]
        return {"mode":self.plan["mode"],"palier":self.index+1,"nombre":len(self.plan["paliers"]),
                "paliers":self.plan["paliers"],"valides":self.valides,"pret":self.pret(t),
                "stable_s":max(0,int(t-self.stable)) if self.stable is not None else 0,
                "reste_s":max(0,math.ceil(duree-(t-self.stable))) if duree is not None and self.stable is not None else duree,
                "issue":self.fin,"transition":self.transition}

    def demander(self):
        self.transition=True
        self.stable=None
        return self.index+1==len(self.plan["paliers"])

    def suivant_confirme(self):
        self.valides=self.index+1
        self.index+=1
        self.transition=False
        self.derniere=None

    def fin_confirmee(self):
        self.valides=len(self.plan["paliers"])
        self.fin="PALIERS_COMPLETS"
        self.transition=False

    def interrompre(self,raison):
        self.fin=raison
        self.transition=False
        self.stable=None
