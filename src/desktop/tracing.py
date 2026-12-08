"""Offner ZPL protocol 3/4, validated coordinate mapping, and paired exports."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json

import matplotlib.tri as mtri
import numpy as np
from formats import midpoint_round, write_grid


@dataclass
class Settings:
    mirror: int = 6
    ret: int = 11
    stop: int = 6
    wave: int = 1
    wavelength: float = .6328
    config: int = 1
    hx: float = 0
    hy: float = 0
    tolerance: float = 1e-7
    iterations: int = 20
    near: float = 1e-4
    diameter: float = 0
    center_x: float = 0
    center_y: float = 0
    angle: float = 0
    flip_x: bool = False
    flip_y: bool = True
    divisions: int = 40
    grid_tolerance: float = .005


@dataclass
class Correction:
    source: object
    x: np.ndarray
    y: np.ndarray
    direct: np.ndarray
    ret: np.ndarray
    center: np.ndarray
    radius: float
    report: dict
    rays: np.ndarray
    cells: np.ndarray | None
    references: np.ndarray
    baseline: tuple | None

    @property
    def mask(self):
        return np.isfinite(self.x)&np.isfinite(self.y)&self.source.mask

    def points(self):
        keep=self.mask
        return np.column_stack((self.x[keep],self.y[keep],self.source.height[keep]))

    def camera_transform(self):
        r,c=np.where(self.mask)
        src=np.column_stack((c,-r)); xy=np.column_stack((self.x[r,c],self.y[r,c]))
        fit=np.linalg.lstsq(src-src.mean(axis=0),xy-xy.mean(axis=0),rcond=None)[0]
        if np.linalg.matrix_rank(fit)<2:
            raise ValueError("有效点不足以确定相机方向。")
        u,_,vt=np.linalg.svd(fit)
        mat=vt.T@u.T
        return np.round(mat) if np.linalg.norm(mat-np.round(mat))<=1e-6 else mat


def camera_samples(data):
    # MATLAB finds valid pixels in column-major order.
    c,r=np.where((data.mask&np.isfinite(data.height)).T)
    xy=np.column_stack((c+data.origin[0],r+data.origin[1]))
    span=np.ptp(xy,axis=0)
    if len(r)<4 or np.any(span==0):
        raise ValueError("有效相机瞳范围不足。")
    norm=(xy-(xy.min(axis=0)+xy.max(axis=0))/2)/(span/2)
    return r,c,xy,norm


def pupil_requests(divisions):
    idx=np.arange(4*divisions+1)
    x,y=np.meshgrid(np.linspace(-1,1,len(idx)),np.linspace(-1,1,len(idx)))
    valid=((idx[:,None]+idx)%2==0)&(x*x+y*y<=1+1e-12)
    c,r=np.where(valid.T)
    return np.column_stack((np.arange(1,len(r)+1),r+1,c+1,x[r,c],y[r,c]))


def prepare(data,s,mode,directory):
    if not (s.ret>s.mirror>=1 and s.stop>=1 and s.wave>=1 and s.config>=1 and s.wavelength>0
            and np.isfinite(s.tolerance) and s.tolerance>0 and 1<=s.iterations<=100 and 0<s.near<.01
            and max(abs(s.hx),abs(s.hy))<=1 and s.diameter>=0 and 4<=s.divisions<=256 and s.grid_tolerance>0):
        raise ValueError("请核对面号、波长、光阑、视场、容差和网格细度。")
    r,c,xy,norm=camera_samples(data)
    forward=mode=="grid"
    if forward:
        request=pupil_requests(s.divisions)
    else:
        if mode=="preview" and len(r)>200:
            keep=midpoint_round(np.linspace(0,len(r)-1,200)).astype(int)
            r,c,xy,norm=r[keep],c[keep],xy[keep],norm[keep]
        request=np.column_stack((np.arange(1,len(r)+1),r+1,c+1,xy,norm))
    job=int(np.random.default_rng().integers(1,2**31-1));angle=np.deg2rad(s.angle)
    header=[4 if forward else 3,job,len(request),s.mirror,s.ret,s.wave,s.config,s.hx,s.hy,s.tolerance,
            s.iterations,1e-5,s.wavelength,s.stop,s.near,s.diameter/2,s.center_x,s.center_y,
            np.cos(angle),np.sin(angle),1-2*s.flip_x,1-2*s.flip_y]
    directory=Path(directory);directory.mkdir(parents=True)
    path=directory/("forward_grid_requests.txt" if forward else "pixel_requests.txt")
    with path.open("x",encoding="ascii") as file:
        np.savetxt(file,[header],fmt="%.17g")
        np.savetxt(file,request,fmt="%.17g")
    with data.path.open("rb") as file:
        digest=hashlib.file_digest(file,"sha256").hexdigest()
    (directory/"offner_session.json").write_text(json.dumps(dict(job=job,mode=mode,source=str(data.path),
        sha256=digest,divisions=s.divisions,grid_tolerance=s.grid_tolerance),ensure_ascii=False),encoding="utf-8")
    return path,len(request)


def csv_table(path):
    with Path(path).open("rb") as file:
        marker=file.read(2)
    encoding="utf-16" if marker in (b"\xff\xfe",b"\xfe\xff") else "utf-8-sig"
    with Path(path).open(encoding=encoding) as file:
        names=[name.strip() for name in file.readline().strip().split(",")]
        values=np.ascontiguousarray(np.loadtxt(file,delimiter=",",ndmin=2))
    if values.shape[1]!=len(names):
        raise ValueError(f"追迹 CSV 字段数错误：{path}")
    return values.view(np.dtype([(name,np.float64) for name in names])).ravel()


def terms(p):
    x,y=p.T
    return np.column_stack((np.ones(len(p)),x,y,x*x,x*y,y*y,x*x*y,x*y*y,x*x*y*y))


def inverse_grid(rays, usable, divisions, targets, limit):
    n=4*divisions+1
    lookup=np.full((n,n),-1,dtype=np.int32)
    lookup[rays["OriginalRow"].astype(int)-1,rays["OriginalColumn"].astype(int)-1]=np.arange(len(rays))
    ret=np.column_stack((rays["ret_x_mm"],rays["ret_y_mm"]))
    mirror=np.column_stack((rays["mirror_x_mm"],rays["mirror_y_mm"]))
    # Most cells can be solved in one vectorized batch.
    rr,cc=np.indices((divisions,divisions));rr=rr.ravel()*4;cc=cc.ravel()*4
    ar,ac=np.meshgrid(np.arange(0,5,2),np.arange(0,5,2),indexing="ij")
    tr,tc=np.meshgrid([1,3],[1,3],indexing="ij")
    anchor=lookup[rr[:,None]+ar.ravel(),cc[:,None]+ac.ravel()]
    check=lookup[rr[:,None]+tr.ravel(),cc[:,None]+tc.ravel()]
    valid=(anchor>=0).all(axis=1)&(check>=0).all(axis=1)&usable[anchor].all(axis=1)&usable[check].all(axis=1)
    source_cells=np.flatnonzero(valid);anchor=anchor[valid];check=check[valid]
    result=np.full_like(targets,np.nan)
    report=np.column_stack((rr+1,rr+5,cc+1,cc+5,np.full(len(rr),np.nan),np.zeros(len(rr))))
    if not len(anchor):
        return result,report
    template=np.array([[0,3,4],[0,4,1],[1,4,5],[1,5,2],[3,6,7],[3,7,4],[4,7,8],[4,8,5]])
    # The template assumes columns ordered by row step (MATLAB anchor order).
    triangle=anchor[:,template]
    corners=ret[triangle]
    u=corners[:,:,1]-corners[:,:,0]; v=corners[:,:,2]-corners[:,:,0]
    area=u[:,:,0]*v[:,:,1]-u[:,:,1]*v[:,:,0]
    signs=np.sign(area[:,0]); unbent=(np.sign(area)==signs[:,None]).all(axis=1)&(signs!=0)
    vertex=ret[anchor]; center=vertex.mean(axis=1); span=np.abs(vertex-center[:,None]).max(axis=1)
    index=np.flatnonzero(unbent&(span>0).all(axis=1))
    if not len(index):
        return result,report
    mat=terms(((vertex[index]-center[index,None])/span[index,None]).reshape(-1,2)).reshape(-1,9,9)
    stable=np.linalg.cond(mat)<1e8
    index=index[stable];mat=mat[stable]
    if not len(index):
        return result,report
    fit=np.linalg.solve(mat,mirror[anchor[index]])
    B=terms(((ret[check[index]]-center[index,None])/span[index,None]).reshape(-1,2)).reshape(-1,4,9)
    error=np.linalg.norm(B@fit-mirror[check[index]],axis=2).max(axis=1)
    report[source_cells[index],4]=error
    pass_error=error<=limit
    dominant=np.sign(signs[index[pass_error]].sum())
    keep=pass_error&(signs[index]==dominant)&(dominant!=0)
    fit=fit[keep];index=index[keep]
    report[source_cells[index],5]=1
    if not len(index):
        return result,report
    triangles=triangle[index].reshape(-1,3)
    if dominant<0:
        triangles=triangles[:,[0,2,1]]
    nodes,remap=np.unique(triangles,return_inverse=True)
    lookup=remap.reshape(triangles.shape)
    finder=mtri.Triangulation(*ret[nodes].T,triangles=lookup).get_trifinder()
    hit=finder(*targets.T); valid_target=hit>=0
    owner=hit[valid_target]//8
    local=(targets[valid_target]-center[index[owner]])/span[index[owner]]
    result[valid_target]=np.einsum("bi,bij->bj",terms(local),fit[owner])
    return result,report


def import_result(data, path, mode, limit=.005, settings=None):
    path=Path(path)
    if not path.name.endswith(".results.csv"):
        raise ValueError("请选择 Zemax 的 .results.csv 文件。")
    request=path.with_name(path.name.removesuffix(".results.csv"))
    with request.open(encoding="utf-8-sig") as handle:
        header=np.fromstring(handle.readline(),sep=" "); q=np.loadtxt(handle,ndmin=2)
    if len(header)!=22 or header[0] not in (3,4):
        raise ValueError("追迹请求协议无效。")
    schema,job,count,mirror,ret,wave,config,hx,hy,tol,_,_,wavelength,stop,near,rad,cx,cy,cos,sin,fx,fy=header
    forward=schema==4
    if (mode=="grid")!=forward or (mode=="full" and count!=data.mask.sum()) or (mode=="preview" and count>200):
        raise ValueError("追迹结果和当前模式不匹配，请选择对应的任务文件。")
    if len(q)!=count or q.shape[1]!=(5 if forward else 7) or not np.isfinite(q).all():
        raise ValueError("追迹请求行数或字段无效。")
    session=path.parent/"offner_session.json"
    if session.is_file():
        m=json.loads(session.read_text(encoding="utf-8"))
        with data.path.open("rb") as f:
            digest=hashlib.file_digest(f,"sha256").hexdigest()
        if m["job"]!=job or m["sha256"]!=digest:
            raise ValueError("当前测量与该追迹任务不一致。")
        limit=float(m["grid_tolerance"])
    if settings is not None:
        angle=np.deg2rad(settings.angle)
        configured=[settings.mirror,settings.ret,settings.wave,settings.config,settings.hx,settings.hy,
                    settings.wavelength,settings.stop,settings.diameter/2,settings.center_x,settings.center_y,
                    np.cos(angle),np.sin(angle),1-2*settings.flip_x,1-2*settings.flip_y]
        if not np.allclose(header[[3,4,5,6,7,8,12,13,15,16,17,18,19,20,21]],configured,atol=1e-10,rtol=0):
            raise ValueError("当前面号、配置、方向或口径与旧任务不一致。")
    rays=csv_table(path); rays=np.sort(rays,order="RequestID")
    if (len(rays)!=count or not all(np.isfinite(rays[name]).all() for name in rays.dtype.names) or
        not np.all(rays["JobID"]==job) or not np.array_equal(rays["RequestID"],np.arange(1,len(q)+1)) or
        not np.array_equal(np.column_stack([rays[n] for n in ("RequestID","OriginalRow","OriginalColumn")]),q[:,:3])):
        raise ValueError("结果缺行、重复或属于其他追迹任务。")
    for key,value in zip(("mirror_surface","ret_surface","wavelength_index","configuration","wavelength_um","stop_surface"),
                         (mirror,ret,wave,config,wavelength,stop)):
        if not np.allclose(rays[key],value,rtol=0,atol=1e-10):
            raise ValueError("结果中的模型参数与请求不符。")
    p=csv_table(str(path)+".pupil.csv")
    if len(p)!=1 or p["JobID"][0]!=job or p["angular_samples"][0]<4:
        raise ValueError("瞳范围文件和任务不符。")
    lo=np.array([p["u_min_mm"][0],p["v_min_mm"][0]]); hi=np.array([p["u_max_mm"][0],p["v_max_mm"][0]])
    radius=float(p["mirror_radius_mm"][0]);center=np.array([cx,cy]);rot=np.array([[cos,sin],[-sin,cos]])
    if not np.isfinite([*lo,*hi,radius]).all() or radius<=0 or np.any(hi<=lo) or (rad>0 and abs(rad-radius)>1e-9):
        raise ValueError("RET 瞳范围或主镜半径无效。")
    ref=np.sort(csv_table(str(path)+".reference.csv"),order="SampleID")
    if len(ref)!=413 or not np.all(ref["JobID"]==job) or not np.array_equal(ref["SampleID"],np.arange(1,414)):
        raise ValueError("近轴及径向参考文件不完整或属于其他任务。")
    for name,expected in (("mirror_surface",mirror),("ret_surface",ret),("stop_surface",stop),("configuration",config),
                          ("wavelength_index",wave),("wavelength_um",wavelength),("field_hx",hx),("field_hy",hy)):
        if not np.allclose(ref[name],expected,rtol=0,atol=1e-10):
            raise ValueError("诊断参考文件与模型设置不一致。")
    base=None
    if np.all(ref["valid"][:9]==1):
        ur=np.column_stack((ref["ret_x_mm"],ref["ret_y_mm"])); mr=np.column_stack((ref["mirror_x_mm"],ref["mirror_y_mm"]))
        differential=np.stack((ur[5]-ur[6],ur[7]-ur[8]))
        if np.linalg.cond(differential)<1e10:
            base=(ur[0],mr[0],np.linalg.solve(differential,np.stack((mr[5]-mr[6],mr[7]-mr[8]))))
    r,c,xy,norm=camera_samples(data)
    targets=(norm*np.array([fx,fy])*(hi-lo)/2+(hi+lo)/2)@rot
    M=np.column_stack((rays["mirror_x_mm"],rays["mirror_y_mm"]))
    good=(rays["valid"]==1)&(rays["ray_error"]==0)&(rays["vignette_surface"]==0)
    inside=good&(np.linalg.norm(M-center,axis=1)<=radius+1e-10)
    cells=None
    if forward:
        if not np.allclose(np.column_stack((rays["launch_px"],rays["launch_py"])),q[:,3:],atol=1e-13,rtol=0):
            raise ValueError("发射瞳采样位置不符。")
        if not np.allclose(np.column_stack((rays["field_hx"],rays["field_hy"])),[hx,hy],atol=1e-12,rtol=0):
            raise ValueError("正向网格的模型视场不符。")
        expected=np.min(np.diff(np.unique(q[:,3])))
        div=round(1/(2*expected))
        if not 4<=div<=256 or not np.allclose(q,pupil_requests(div),atol=1e-13,rtol=0):
            raise ValueError("发射瞳网格布局无效。")
        xy,cells=inverse_grid(rays,inside,div,targets,limit)
        usable=np.isfinite(xy).all(axis=1)&(np.linalg.norm(xy-center,axis=1)<=radius+1e-10)
    else:
        lookup=np.full(data.mask.shape,-1,dtype=int); lookup[r,c]=np.arange(len(r))
        rows,cols=q[:,1:3].astype(int).T-1
        if np.any(rows<0) or np.any(cols<0) or np.any(rows>=data.mask.shape[0]) or np.any(cols>=data.mask.shape[1]):
            raise ValueError("请求中的像素超出测量范围。")
        indices=lookup[rows,cols]
        if np.any(indices<0) or not np.allclose(q[:,3:5],xy[indices],atol=1e-13,rtol=0) or not np.allclose(q[:,5:7],norm[indices],atol=1e-13,rtol=0):
            raise ValueError("原始像素或归一化坐标不符。")
        ret_targets=targets[indices]
        if not np.allclose(np.column_stack((rays["target_u_mm"],rays["target_v_mm"])),ret_targets,atol=2e-12,rtol=1e-14):
            raise ValueError("结果中的 RET 目标与当前测量不符。")
        hit=np.column_stack((rays["ret_x_mm"],rays["ret_y_mm"]))
        if np.any(np.linalg.norm(hit[good]-ret_targets[good],axis=1)>tol+1e-12):
            raise ValueError("成功光线的 RET 残差超限。")
        xys=np.full_like(targets,np.nan);xys[indices[inside]]=M[inside];xy=xys
        usable=np.isfinite(xy).all(axis=1)
    x=np.full(data.mask.shape,np.nan); y=x.copy(); ret_grid=np.full((*data.mask.shape,2),np.nan)
    x[r[usable],c[usable]]=xy[usable,0];y[r[usable],c[usable]]=xy[usable,1];ret_grid[r,c]=targets
    if not usable.any():
        raise ValueError("没有通过校验的校正点，请核对追迹参数或加密网格。")
    report=dict(mode="grid" if forward else ("preview" if count<len(r) else "full"),source=str(data.path),
                result_file=str(path),requests=int(count),valid_rays=int(good.sum()),mapped=int(usable.sum()),
                input_pixels=len(r),coverage=float(usable.mean()))
    if forward:
        accepted=cells[:,5]!=0
        report.update(divisions=div,grid_tolerance_mm=limit,passed_cells=int(accepted.sum()),
                      total_cells=len(cells),max_check_um=float(np.max(cells[accepted,4])*1000))
    return Correction(data,x,y,np.isfinite(x)&(not forward),ret_grid,center,radius,report,rays,cells,ref,base)


def camera_grid(result, spacing, continuous=False, *, camera_aligned=True, aggregate="nearest"):
    if np.ndim(spacing)==0:
        step=np.array([float(spacing),float(spacing)],dtype=float)
    else:
        step=np.asarray(spacing,dtype=float).ravel()
        if step.size!=2:
            raise ValueError("输出间距必须为正数或 (dx, dy) 二元组。")
    if not np.isfinite(step).all() or np.any(step<=0):
        raise ValueError("输出间距必须为正数。")
    if aggregate not in ("nearest","weighted"):
        raise ValueError("落格模式仅支持 nearest 或 weighted。")
    source=result.points(); transform=result.camera_transform() if camera_aligned else np.eye(2)
    on_grid=source[:,:2]@transform
    cells=midpoint_round(on_grid/step).astype(np.int64)
    lo=cells.min(axis=0); hi=cells.max(axis=0);w,h=np.maximum(hi-lo+1,2)
    if w*h>5_000_000 or max(w,h)>32767:
        raise ValueError("输出网格过大，请增大间距。")
    index=(cells[:,1]-lo[1])*w+(cells[:,0]-lo[0]);d=np.linalg.norm(cells*step-on_grid,axis=1)
    r,c=np.where(result.mask)
    order=np.lexsort((c*result.mask.shape[0]+r,d,index))
    first=np.r_[True,np.diff(index[order])!=0]; take=order[first]
    z=np.full((h,w),np.nan)
    if aggregate=="weighted":
        unique_idx,inv=np.unique(index,return_inverse=True)
        exact=d==0
        if exact.any():
            exact_counts=np.bincount(inv,weights=exact.astype(float))
            has_exact=exact_counts>0
            exact_sums=np.bincount(inv,weights=np.where(exact,source[:,2],0.0))
        else:
            has_exact=np.zeros(len(unique_idx),dtype=bool)
        safe_d=np.where(exact,1.0,d)
        weights=np.where(exact,0.0,1.0/safe_d)
        w_sum=np.bincount(inv,weights=weights)
        z_sum=np.bincount(inv,weights=weights*source[:,2])
        cell_z=np.empty(len(unique_idx),dtype=float)
        if has_exact.any():
            cell_z[has_exact]=exact_sums[has_exact]/exact_counts[has_exact]
        non_exact=~has_exact
        if non_exact.any():
            cell_z[non_exact]=z_sum[non_exact]/w_sum[non_exact]
        z.flat[unique_idx]=cell_z
    else:
        z.flat[index[take]]=source[take,2]
    filled=0
    if continuous:
        ar,ac=np.where(result.mask[:-1,:-1]&result.mask[1:,:-1]&result.mask[:-1,1:]&result.mask[1:,1:])
        count=np.full(result.mask.shape,-1,dtype=int);count[result.mask]=np.arange(len(source))
        a=count[ar,ac];b=count[ar,ac+1];c=count[ar+1,ac];e=count[ar+1,ac+1]
        tri=np.concatenate((np.stack((a,b,e),axis=1),np.stack((a,e,c),axis=1)))
        if len(tri):
            u=on_grid[tri[:,1]]-on_grid[tri[:,0]];v=on_grid[tri[:,2]]-on_grid[tri[:,0]]
            sign=np.sign(u[:,0]*v[:,1]-u[:,1]*v[:,0])
            first,second=np.split(sign,2);s=np.sign(first[first==second].sum()); valid=(first==s)&(second==s)&(s!=0)
            tri=tri[np.tile(valid,2)]
            if s<0:
                tri=tri[:,[0,2,1]]
            if len(tri):
                mesh=mtri.Triangulation(*on_grid.T,triangles=tri)
                interp=mtri.LinearTriInterpolator(mesh,source[:,2])
                er,ec=np.where(~np.isfinite(z)); values=interp((lo[0]+ec)*step[0],(lo[1]+er)*step[1])
                v=~np.ma.getmaskarray(values); z[er[v],ec[v]]=values.data[v]; filled=int(v.sum())
    center=result.center@transform
    corner=np.array([np.floor((center[0]-result.radius)/step[0]),np.ceil((center[1]+result.radius)/step[1])])
    origin=[int(lo[0]-corner[0]),int(corner[1]-(lo[1]+h-1))]
    report=dict(grid_reference_mm=(corner*step).tolist(),grid_to_mirror_row_matrix=transform.T.tolist(),
                step_x_mm=float(step[0]),step_y_mm=float(step[1]),aggregate=aggregate,
                grid_equation="GridXY = [grid_reference_mm[0]+col*step_x_mm, grid_reference_mm[1]-row*step_y_mm]",
                sampling="continuous" if continuous else "original", preserved_cells=len(take),filled_cells=filled,
                collisions=len(cells)-len(take),rounding_rms_mm=float(np.sqrt(np.mean(d[take]**2))),mapping=result.report)
    return np.flipud(z),origin,report


def export_result(result, path, kind, spacing, continuous):
    path=Path(path)
    if kind in ("dat","zygo"):
        height,origin,info=camera_grid(result,spacing,continuous)
        return write_grid(path,result.source,height,origin,spacing,info)
    if kind=="points":
        with path.open("x",encoding="ascii") as file:
            xyz=result.points();xyz[:,2]/=1e6;np.savetxt(file,xyz,fmt="%.17g")
        path.with_name(path.name+".json").write_text(json.dumps(dict(units=["mm"]*3,mapping=result.report),ensure_ascii=False),encoding="utf-8")
        return
    path.mkdir(parents=True)
    export_result(result,path/"corrected_points_mm.xyz","points",spacing,continuous)
    height,origin,info=camera_grid(result,spacing,continuous)
    write_grid(path/"corrected_surface.dat",result.source,height,origin,spacing,info)
    write_grid(path/"corrected_surface.xyz",result.source,height,origin,spacing,info)
    np.savez_compressed(path/"corrected_surface.npz",x=result.x,y=result.y,height=result.source.height,mask=result.mask,ret=result.ret,direct=result.direct)
    for name,arr in (("X_mm",result.x),("Y_mm",result.y),("values_nm",result.source.height),("valid_mask",result.mask),("direct_trace_mask",result.direct)):
        np.savetxt(path/(name+".csv"),arr,delimiter=",",fmt="%.17g")
    np.savetxt(path/"trace_results.csv",result.rays,delimiter=",",header=",".join(result.rays.dtype.names),comments="",fmt="%.17g")
    np.savetxt(path/"near_axis_and_radial_reference.csv",result.references,delimiter=",",header=",".join(result.references.dtype.names),comments="",fmt="%.17g")
    ids=result.mask;r,c=np.where(ids);ox,oy=result.source.origin
    entries=np.column_stack((r+1,c+1,c+ox,r+oy,result.ret[ids],result.points(),result.direct[ids]))
    np.savetxt(path/"mapped_original_points.csv",entries,delimiter=",",comments="",fmt="%.17g",
               header="OriginalRow,OriginalColumn,CameraX_px,CameraY_px,RET_X_mm,RET_Y_mm,MirrorX_mm,MirrorY_mm,Height_nm,Direct")
    if result.baseline is not None:
        ret0,mirror0,A=result.baseline
        rays=result.rays
        UV=np.column_stack((rays["ret_x_mm"],rays["ret_y_mm"]));XY=np.column_stack((rays["mirror_x_mm"],rays["mirror_y_mm"]))
        predicted=(UV-ret0)@A+mirror0;delta=XY-predicted;delta[rays["valid"]!=1]=np.nan
        np.savetxt(path/"pixel_displacement.csv",np.column_stack((rays["RequestID"],predicted,delta)),delimiter=",",fmt="%.17g",comments="",
                   header="RequestID,TheoryX_mm,TheoryY_mm,DeltaX_mm,DeltaY_mm")
        fans=result.references[9:]
        ret=np.column_stack((fans["ret_x_mm"],fans["ret_y_mm"]));mx=np.column_stack((fans["mirror_x_mm"],fans["mirror_y_mm"]))
        theory=np.linalg.norm((ret-ret0)@A,axis=1); actual=np.linalg.norm(mx-mirror0,axis=1)
        theory[fans["valid"]!=1]=np.nan;actual[fans["valid"]!=1]=np.nan
        np.savetxt(path/"radial_distortion.csv",np.column_stack((np.repeat(np.arange(1,5),101),theory,actual,actual-theory)),
                   delimiter=",",fmt="%.17g",comments="",header="FanIndex,TheoryRadius_mm,ActualRadius_mm,RadialShift_mm")
    if result.cells is not None:
        np.savetxt(path/"mapping_grid_checks.csv",result.cells,delimiter=",",header="FirstRow,LastRow,FirstColumn,LastColumn,MaxCheckError_mm,Passed",comments="",fmt="%.17g")
    (path/"metadata.json").write_text(json.dumps(info,indent=2,ensure_ascii=False),encoding="utf-8")
    (path/"diagnostic_report.md").write_text("# 坐标校正报告\n\n"+"\n".join(f"- {key}：{value}" for key,value in result.report.items()),encoding="utf-8")
