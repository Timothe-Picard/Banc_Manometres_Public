"""Reproduction des figures et calculs de SIMBA, à partir des exports bruts."""
from pathlib import Path
import csv
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
base=Path(__file__).resolve().parent
fig=base.parent/'figures'
data=base/'simba-csv'
plt.rcParams.update({'font.size':10,'axes.labelsize':10,'legend.fontsize':9,'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42,'figure.facecolor':'white','axes.facecolor':'white'})
blue='#173c54'; orange='#b55a1c'; green='#24765d'
def read(p):
 with p.open(encoding='utf-8-sig') as s: header=next(csv.reader(s))
 x=np.loadtxt(p,delimiter=',',skiprows=1)
 return {k.split(' - ')[0]:(x[:,i-1],x[:,i]) for i,k in enumerate(header) if 'Voltage' in k}
def save(figure,name):
 figure.tight_layout();figure.savefig(fig/name,bbox_inches='tight');plt.close(figure)
def fmt(x):return f'{x:.6f}'
P=np.arange(0,301,50)
Y=np.array([read(data/f'pression_{p:03d}mbar.csv')['VP3'][1][-1] for p in P])
Yth=.5+.0112896*P
a,b=np.polyfit(P,Y,1);yh=a*P+b
r2=1-np.sum((Y-yh)**2)/np.sum((Y-Y.mean())**2)
print('LINEARITE',a,b,r2,max(abs(Y-yh))*1000,max(abs(Y-Yth))*1000)
with (base/'simba-linearite.csv').open('w',newline='') as s:
 w=csv.writer(s);w.writerow(['pression_mbar','theorie_V','simba_V','ecart_mV']);w.writerows(zip(P,Yth,Y,(Y-Yth)*1000))
F=np.array([1,5,9.7,20,50,100]);computed=[]
for f in F:
 p=data/f'bode_{f:g}Hz.csv'.replace('.','_').replace('_csv','.csv')
 d=read(p)
 end=d['AC1'][0][-1];tt=np.linspace(end-3/f,end,3001)
 A=np.column_stack([np.ones(len(tt)),np.sin(2*np.pi*f*tt),np.cos(2*np.pi*f*tt)])
 def phasor(key):
  t,v=d[key];y=np.interp(tt,t,v);c=np.linalg.lstsq(A,y,rcond=None)[0];return complex(c[1],c[2])
 z=phasor('AC1');v=phasor('VP1');out=phasor('VP3')
 h=v/z;hth=1/(1+1j*2*np.pi*f*.0164)
 computed.append([f,end,abs(z),abs(v),20*np.log10(abs(h)),np.angle(h,deg=True),20*np.log10(abs(hth)),np.angle(hth,deg=True),abs(out/z)])
B=np.array(computed);print(B)
with (base/'simba-bode.csv').open('w',newline='') as s:
 w=csv.writer(s);w.writerow(['frequence_Hz','duree_s','amplitude_entree_V','amplitude_filtre_V','gain_simba_dB','phase_simba_deg','gain_theorie_dB','phase_theorie_deg','gain_ADC_V_V']);w.writerows(B)
f=np.logspace(-1,3,1000);h=1/(1+1j*2*np.pi*f*.0164)
g,ax=plt.subplots(2,1,figsize=(6.8,4.7),sharex=True)
for axis,th,sim,cut,ylabel in [(ax[0],20*np.log10(abs(h)),B[:,4],-3.0103,'Gain (dB)'),(ax[1],np.angle(h,deg=True),B[:,5],-45,'Phase (°)')]:
 axis.semilogx(f,th,color=blue,lw=1.6,label='Modèle RC théorique')
 axis.semilogx(F,sim,'o',mfc='white',mec=orange,mew=1.5,ms=5.5,label='Points SIMBA')
 axis.axvline(1/(2*np.pi*.0164),color=green,ls='--',lw=1,label='Coupure : 9,70 Hz')
 axis.axhline(cut,color='gray',ls=':',lw=.8)
 axis.grid(True,which='both',alpha=.2);axis.set_ylabel(ylabel);axis.set_xlim(.5,180)
ax[0].legend(loc='lower left',frameon=False,ncol=1);ax[1].set_xlabel('Fréquence (Hz)')
save(g,'bode-mpx-simba.pdf')
g,ax=plt.subplots(2,1,figsize=(6.8,4.9),sharex=True,gridspec_kw={'height_ratios':[2,1]})
ax[0].plot(P,Yth,color=blue,label='Loi nominale');ax[0].plot(P,Y,'o',mfc='white',mec=orange,mew=1.4,label='SIMBA (VP3)')
ax[0].set_ylabel('Tension (V)');ax[0].legend(frameon=False,loc='upper left');ax[0].grid(alpha=.2)
ax[1].axhline(0,color='gray',lw=.8);ax[1].plot(P,(Y-Yth)*1000,'o-',color=orange,lw=1.1);ax[1].set_ylabel('Écart (mV)');ax[1].set_xlabel('Pression équivalente (mbar)');ax[1].grid(alpha=.2);ax[1].set_xticks(P)
save(g,'linearite-mpx-simba.pdf')
d=read(data/'pression_300mbar.csv')
g,ax=plt.subplots(2,1,figsize=(6.8,4.7),sharex=True)
t,v=d['VP1'];ax[0].plot(t*1000,v*1000,color=orange,label='VP1 simulé')
ax[0].plot(t*1000,28.8*(1-np.exp(-t/.0164)),ls='--',color=blue,label='Modèle RC idéal')
ax[0].axvline(16.4,color=green,lw=1,ls=':');ax[0].set_ylabel('Différentiel (mV)');ax[0].legend(frameon=False)
for key,c,ls in [('VP2',blue,'-'),('VP3',orange,'--'),('VP4',green,'-')]:
 t,v=d[key];ax[1].plot(t*1000,v,color=c,ls=ls,label=key)
ax[1].set_xlabel('Temps (ms)');ax[1].set_ylabel('Tension (V)');ax[1].legend(frameon=False,ncol=3,loc='lower right')
for a in ax:a.grid(alpha=.2);a.set_xlim(0,150)
save(g,'transitoire-mpx-simba.pdf')
