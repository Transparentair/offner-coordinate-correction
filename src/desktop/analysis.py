"""Wavefront reconstruction in the instrument's calibrated units."""
from collections import deque
from dataclasses import dataclass
from math import factorial
from pathlib import Path
import json

import numpy as np
from scipy import linalg
from scipy.io import savemat


@dataclass
class Options:
    order: int = 6
    piston: bool = True
    tilt: bool = True
    defocus: bool = False
    unwrap: str = "auto"
    opd: bool = False
    opd_factor: float = 2
    wavelength: float = 632.8
    pitch: float = 0
    pupil: tuple | None = None
    fixed_normalization: bool = False
    remove: tuple = ()


def aperture(mask):
    row,col=np.where(mask)
    if not len(row):
        raise ValueError("口径内没有有效像素。")
    cx=(col.min()+col.max())/2;cy=(row.min()+row.max())/2
    radius=np.max(np.hypot(col-cx,row-cy))
    if radius<=0:
        raise ValueError("有效口径退化。")
    return float(cx),float(cy),float(radius)


def unwrap_phase(phase,mask):
    h,w=phase.shape
    p=phase.ravel(); valid=mask.ravel()
    out=np.full(len(p),np.nan)
    col,row=np.diff(phase,axis=1),np.diff(phase,axis=0)
    dx=np.arctan2(np.sin(col),np.cos(col)); dy=np.arctan2(np.sin(row),np.cos(row))
    seed=int(np.flatnonzero(mask.T)[0]); c,r=divmod(seed,h)
    seed=r*w+c;out[seed]=p[seed];front=deque([seed])
    for_offset=((-1,0),(1,0),(0,-1),(0,1))
    while front:
        ij=front.popleft();r,c=divmod(ij,w)
        for dr,dc in for_offset:
            nr,nc=r+dr,c+dc;k=nr*w+nc
            if 0<=nr<h and 0<=nc<w and valid[k] and np.isnan(out[k]):
                delta=p[k]-p[ij];out[k]=out[ij]+np.arctan2(np.sin(delta),np.cos(delta));front.append(k)
    if np.isnan(out[valid]).any():
        raise ValueError("包裹相位的有效区不连通，请选择一个连通口径。")
    result=out.reshape(h,w)
    clashes=np.count_nonzero(np.abs(np.diff(result,axis=1)-dx)>np.pi)+np.count_nonzero(np.abs(np.diff(result,axis=0)-dy)>np.pi)
    if clashes:
        raise ValueError(f"解包裹发现 {clashes} 条不一致的边。")
    return result


def zernike(x,y,order):
    modes=[(n,m) for n in range(order+1) for m in range(-n,n+1,2)]
    grid=np.empty((len(x),len(modes)),order="F")
    rho=np.hypot(x,y); angle=np.arctan2(y,x)
    powers=[rho**n for n in range(order+1)]
    for idx,(n,m) in enumerate(modes):
        a=abs(m)
        radial=np.zeros(len(x))
        for k in range((n-a)//2+1):
            coef=(-1)**k*factorial(n-k)/(factorial(k)*factorial((n+a)//2-k)*factorial((n-a)//2-k))
            radial+=coef*powers[n-2*k]
        if m:
            radial*=np.sin(a*angle) if m<0 else np.cos(a*angle)
        grid[:,idx]=radial*np.sqrt((n+1)*(2 if m else 1))
    return grid,modes


def noll(n,m):
    idx=n*(n+1)//2
    for a in range(n%2,n+1,2):
        for _ in range(2 if a else 1):
            idx+=1
            if m==(-a if idx%2 else a):
                return idx
    raise ValueError("非法 Zernike 模式。")


def metrics(z,wavelength):
    points=z[np.isfinite(z)]
    pv=np.ptp(points);rms=np.std(points)
    return dict(count=len(points),pv_nm=float(pv),rms_nm=float(rms),mean_nm=float(np.mean(points)),
                pv_waves=float(pv/wavelength),rms_waves=float(rms/wavelength))


def reconstruct(data,opt,roi=None):
    if not (0<=opt.order<=10 and opt.wavelength>0 and opt.opd_factor>0):
        raise ValueError("波长、倍率或 Zernike 阶数无效。")
    if (opt.tilt and opt.order<1) or (opt.defocus and opt.order<2):
        raise ValueError("所选阶数无法支持去倾斜或去离焦。")
    mask=data.mask&np.isfinite(data.phase)
    full=mask.copy()
    if roi is not None:
        mask &= roi
    chosen=opt.pupil if roi is None and opt.pupil is not None else aperture(mask)
    cx,cy,rad=chosen
    Y,X=np.ogrid[:mask.shape[0],:mask.shape[1]]
    mask &= np.hypot(X-cx,Y-cy)<=rad*(1+1e-12)
    if opt.fixed_normalization:
        cx,cy,rad=aperture(full)
    row,col=np.where(mask);x=(col-cx)/rad;y=(cy-row)/rad
    terms=(opt.order+1)*(opt.order+2)//2
    if len(row)<max(6,terms) or len(row)*terms>50_000_000:
        raise ValueError("有效点数不适合当前 Zernike 阶数。")
    unwrap=opt.unwrap=="on" or (opt.unwrap=="auto" and data.wrapped)
    phase=unwrap_phase(data.phase,mask) if unwrap else data.phase
    value=phase[mask]*(opt.wavelength*data.scale*data.obliquity/(2*np.pi))
    if opt.opd:
        value*=opt.opd_factor
    A,nm=zernike(x,y,opt.order)
    Q,R=linalg.qr(A,mode="economic",check_finite=False)
    cond=np.linalg.cond(R)
    if not np.isfinite(cond) or cond>1e10:
        raise ValueError("当前掩膜的 Zernike 拟合条件数过大。")
    coef=linalg.solve_triangular(R,Q.T@value,check_finite=False);del Q,R
    remove=np.array([(n==0 and opt.piston) or (n==1 and opt.tilt) or (n==2 and m==0 and opt.defocus) for n,m in nm]);low=np.zeros(len(nm))
    if remove.any():
        low[remove]=linalg.lstsq(A[:,remove],value,check_finite=False)[0]
    processed=value-A@low
    fit=coef-low
    index=np.array([noll(n,m) for n,m in nm]);requested=set(opt.remove)-({4} if opt.defocus else set())
    if requested-set(index):
        raise ValueError("所选剔除项超出当前 Zernike 阶数。")
    geometric=np.where(np.isin(index,list(requested)),fit,0)
    after=processed-A@geometric
    residual=processed-A@fit
    rr=x*x+y*y
    power=linalg.lstsq(np.column_stack((np.ones_like(x),x,y,rr)),value,check_finite=False)[0][3]*rr.max()
    def frame(values):
        result=np.full(mask.shape,np.nan);result[mask]=values
        return result
    maps={"原始":frame(value),"处理后":frame(processed),"拟合":frame(A@fit),"拟合残差":frame(residual),
          "剔除后":frame(after),"剔除差值":frame(processed-after),"已去低阶":frame(A@low)}
    coeff=np.column_stack((np.arange(1,len(index)+1),index,np.array(nm),coef,low,fit,geometric,fit-geometric))
    return dict(maps=maps,pattern=mask,coeff=coeff,condition=float(cond),power_nm=float(power),
                pupil=(cx,cy,rad),evaluation=chosen,unwrap=bool(unwrap),requested_remove=sorted(opt.remove),
                actual_remove=sorted(requested),wavelength=opt.wavelength,pitch=opt.pitch,opd=opt.opd,
                opd_factor=float(opt.opd_factor),
                axis_x=(np.arange(mask.shape[1])-cx)*(opt.pitch or 1),axis_y=(cy-np.arange(mask.shape[0]))*(opt.pitch or 1),user_mask=roi)


def export_analysis(paths,data,result):
    directory=Path(paths);directory.mkdir(parents=True)
    names={"原始":"Original_nm","处理后":"Processed_nm","拟合":"Fitted_nm","拟合残差":"Residual_nm",
           "剔除后":"AfterRemoval_nm","剔除差值":"Difference_nm","已去低阶":"Removed_nm"}
    matrices={name:result["maps"][label] for label,name in names.items()}
    for name,z in matrices.items():
        np.savetxt(directory/(name+".csv"),z,delimiter=",",fmt="%.17g")
    np.savetxt(directory/"valid_mask.csv",result["pattern"],delimiter=",",fmt="%d")
    np.savetxt(directory/"zernike_coefficients.csv",result["coeff"],delimiter=",",fmt="%.17g",comments="",
               header="Sequence,NollIndex,n,m,Original_nm,Removed_nm,Processed_nm,GeometricRemoved_nm,AfterRemovalCoefficient_nm")
    for axis in ("x","y"):
        np.savetxt(directory/(axis.upper()+"_axis.csv"),result["axis_"+axis],delimiter=",",fmt="%.17g")
    savemat(directory/"wavefront_result.mat",dict(**matrices, Mask=result["pattern"],Coefficients=result["coeff"],
                                                X=result["axis_x"],Y=result["axis_y"]),do_compression=True)
    if result["user_mask"] is not None:
        np.savetxt(directory/"user_mask.csv",result["user_mask"],delimiter=",",fmt="%d")
    summary={k:v for k,v in result.items() if k not in ("maps","pattern","coeff","axis_x","axis_y","user_mask")}
    summary.update(source=str(data.path),stats={k:metrics(z,result["wavelength"]) for k,z in result["maps"].items()})
    (directory/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    fig=Figure(figsize=(10,7),layout="constrained");FigureCanvasAgg(fig)
    for axis,label in zip(fig.subplots(2,2).ravel(),("Original_nm","AfterRemoval_nm","Residual_nm","Difference_nm")):
        axis.set_title(label.replace("_nm", " (nm)"));image=axis.imshow(matrices[label],cmap="turbo");fig.colorbar(image,ax=axis)
    fig.savefig(directory/"overview.png",dpi=150)
