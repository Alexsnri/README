"""Parar al llegar a la meta del día, con el camino real minuto a minuto: ruptura US100, stop al otro lado del rango,
stop a la entrada en +1R; se compara salir 15:55 contra cerrar al tocar +1R, +2R, +3R (con 0.5% de riesgo: +0.5/1/1.5%). Uso: python meta_dia.py DATOS"""
import sys

import numpy as np
from decide_dev import prepare
days,X,tr,_=prepare(sys.argv[1],'US100','2015-01-01','2027-01-01')
R={k:[] for k in (1,2,3,5,99)}
for r in range(len(days)):
    if not np.isfinite(X[r,60:476]).all(): continue
    x=X[r]; hi,lo=x[60:90,1].max(),x[60:90,2].min()
    if not hi>lo: continue
    for j in range(94,240,5):
        d=1 if x[j,3]>hi else -1 if x[j,3]<lo else 0
        if d: break
    if not d: continue
    e=x[j+1,0]*(1+d*.64e-4*.625); s0=lo if d>0 else hi; sd=abs(e-s0)
    for k in R:
        st,res=s0,None
        for m in range(j+1,475):
            o,h,l,c=x[m]
            a,b=(l,h) if d>0 else (h,l)
            if d*(a-st)<=0: res=d*((o if d*(o-st)<=0 else st)-e)/sd; break
            if d*(b-e)>=k*sd: res=k; break
            if d*(c-e)>=sd: st=e if d*(e-st)>0 else st
        if res is None: res=d*(x[475,0]-e)/sd
        R[k].append(res-.64e-4*.625*e/sd)
for k,v in R.items():
    v=np.array(v); print('salir a',k,'R' if k<99 else '(cierre del día)',len(v),'trades | media',round(v.mean(),3),'R | acierto',f'{(v>0).mean():.0%}','| t',round(v.mean()/v.std()*len(v)**.5,1), '| riesgo 0.5%: anual aprox',f'{v.mean()*.005*len(v)/11.9:+.1%}')
