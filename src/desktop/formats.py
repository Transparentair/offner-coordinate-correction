"""ZYGO measurement formats and portable, verified grid exports."""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import struct
import json

import numpy as np


INVALID = 0x7FFFFFF8
RESOLUTIONS = (4096, 32768, 131072)


@dataclass
class Measurement:
    path: Path
    height: np.ndarray
    phase: np.ndarray
    mask: np.ndarray
    origin: tuple
    wavelength: float  # nm
    scale: float
    obliquity: float
    pitch: float  # mm
    wrapped: int = 0
    intensity: np.ndarray | None = None
    meta: dict | None = None
    sha256: str | None = None


def read_measurement(path, endian="auto"):
    path = Path(path)
    if path.suffix.lower() == ".dat":
        return read_dat(path, endian)
    if path.suffix.lower() == ".xyz":
        return read_xyz(path)
    raise ValueError("请选择 MetroPro DAT 或标准 ZYGO XYZ。")


def read_dat(path, endian):
    raw = path.read_bytes()
    if len(raw) < 834:
        raise ValueError("DAT 文件头被截断。")

    def at(code, offset):
        return struct.unpack_from(">" + code, raw, offset)

    magic, version, header = at("Ihi", 0)
    if version not in (1, 2, 3) or magic != 0x881B036E + version:
        raise ValueError("仅支持 MetroPro 二进制 DAT 格式 1、2、3。")
    if not (4096 if version == 3 else 834) <= header <= len(raw):
        raise ValueError("DAT 头长无效。")
    ix, iy, iw, ih, frames, max_i, ibytes = at("hhhhhhi", 48)
    x, y, w, h, pbytes = at("hhhhi", 64)
    scale, wavelength, na, obliquity, magnification, spacing = at("6f", 164)
    tag, = at("h", 218)
    wrapped, = at("h", 374)
    if w <= 0 or h <= 0 or pbytes != w*h*4 or w*h > 50_000_000:
        raise ValueError("DAT 相位矩阵尺寸无效。")
    if not 0 <= ibytes <= 200_000_000 or header+ibytes+pbytes > len(raw):
        raise ValueError("DAT 数据块被截断或超出容量。")
    if not 0 <= tag <= (1 if version == 1 else 2) or not all(np.isfinite([scale,wavelength,obliquity])) or min(scale,wavelength,obliquity)<=0:
        raise ValueError("DAT 相位分辨率或单位换算参数无效。")
    intensity = None
    if ibytes:
        frames = frames or 1
        if min(iw, ih, frames) <= 0 or ibytes != iw*ih*frames*2:
            raise ValueError("DAT 强度块尺寸无效。")
        words = np.frombuffer(raw, dtype=">u2", count=ibytes//2, offset=header)
        if endian == "auto":
            little = words.byteswap()
            big_ok, little_ok = np.all(words <= max_i), np.all(little <= max_i)
            if big_ok != little_ok:
                endian = "big" if big_ok else "little"
            elif np.array_equal(words, little):
                endian = "big"
            else:
                raise ValueError("强度字节序有歧义，请手动选择大端或小端后重新读取。")
        intensity = (words if endian == "big" else words.byteswap()).astype(np.uint16).reshape(frames,ih,iw)
    counts = np.frombuffer(raw, dtype=">i4", count=w*h, offset=header+ibytes).reshape(h,w)
    mask = counts < INVALID
    if not mask.any():
        raise ValueError("文件没有有效相位点。")
    gain = wavelength*1e9*scale*obliquity/RESOLUTIONS[tag]
    return Measurement(path, np.where(mask,counts*gain,np.nan),
                       np.where(mask,counts*(2*np.pi/RESOLUTIONS[tag]),np.nan),
                       mask, (x,y), wavelength*1e9, scale, obliquity, spacing*1e3, wrapped, intensity,
                       dict(format=f"MetroPro {version}", header=header, resolution=RESOLUTIONS[tag],
                            numerical_aperture=na, magnification=magnification, intensity_origin=(ix,iy),
                            intensity_endian=endian if ibytes else "absent"),
                       sha256=hashlib.sha256(raw).hexdigest())


def read_xyz(path):
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig")
    blocks = re.split(r"(?m)^\s*#\s*$", text)
    if len(blocks)!=3 or blocks[2].strip():
        raise ValueError("标准 XYZ 的数据分隔符不完整。")
    lines=blocks[0].strip().splitlines()
    if len(lines) not in (13,14) or lines[0].strip()!="Zygo XYZ Data File - Format 1":
        raise ValueError("仅支持 ZYGO XYZ Format 1；三列物理点表需要使用相应的点表读取工具。")
    x,y,w,h=map(int,lines[3].split())
    _,scale,wavelength,na,obliquity,mag,pitch,_=map(float,lines[7].split())
    if min(w,h)<=0 or min(x,y)<0 or w*h>5_000_000 or min(scale,wavelength,obliquity)<=0 or pitch<0 or not all(np.isfinite([scale,wavelength,obliquity,pitch])):
        raise ValueError("XYZ 网格或单位无效。")
    tokens=blocks[1].strip().replace("No Data","nan").replace("NO DATA","nan")
    values=np.fromstring(tokens,sep=" ")
    if values.size != w*h*3:
        raise ValueError("XYZ 点数与网格不符。")
    column,row,z=values.reshape(-1,3).T
    if not (np.all(column==column.astype(int)) and np.all(row==row.astype(int)) and
            np.all((column>=x)&(column<x+w)&(row>=y)&(row<y+h)) and not np.isinf(z).any()):
        raise ValueError("XYZ 像素索引或高度无效。")
    indices=(row.astype(int)-y)*w+(column.astype(int)-x)
    if np.unique(indices).size!=w*h:
        raise ValueError("XYZ 有重复像素。")
    height=np.empty((h,w)); height.flat[indices]=z*1000
    mask=np.isfinite(height)
    if not mask.any():
        raise ValueError("XYZ 没有有效高度。")
    return Measurement(path,height,height/(wavelength*1e9*scale*obliquity)*(2*np.pi),mask,(x,y),
                       wavelength*1e9,scale,obliquity,pitch*1e3,
                       meta=dict(format="ZYGO XYZ 1", numerical_aperture=na, magnification=mag),
                       sha256=hashlib.sha256(raw).hexdigest())


def midpoint_round(values):
    return np.copysign(np.floor(np.abs(values)+.5),values)


def write_grid(path, measurement, height, origin, pitch, metadata):
    path=Path(path)
    sidecar=path.with_name(path.name+".json")
    if path.exists() or sidecar.exists():
        raise FileExistsError("输出文件已存在，请选择新文件名。")
    if measurement.wrapped:
        raise ValueError("请先处理包裹相位，再导出标准测量文件。")
    h,w=height.shape; x,y=origin
    mask=np.isfinite(height)
    s,wl,o,px=map(float,np.float32([measurement.scale,measurement.wavelength*1e-9,measurement.obliquity,pitch*1e-3]))
    quant=wl*1e9*s*o/32768
    if not mask.any() or min(x,y)<0 or max(x+w,y+h)>32767:
        raise ValueError("输出网格范围无效。")
    if path.suffix.lower()==".dat":
        header=bytearray(834)
        struct.pack_into(">Ihi",header,0,0x881B036F,1,834)
        struct.pack_into(">hhhhi",header,64,x,y,w,h,4*w*h)
        struct.pack_into(">6f",header,164,s,wl,0,o,0,px)
        struct.pack_into(">h",header,218,1)
        struct.pack_into(">hh",header,234,x+w,y+h)
        counts=midpoint_round(height[mask]/quant)
        if np.any((counts<-(2**31))|(counts>=INVALID)):
            raise ValueError("输出高度超出 DAT 的相位计数范围。")
        payload=np.full((h,w),INVALID,dtype=">i4");payload[mask]=counts
        with path.open("xb") as handle:
            handle.write(header);handle.write(payload.tobytes())
        tolerance=quant/2+1e-9
    elif path.suffix.lower()==".xyz":
        header=["Zygo XYZ Data File - Format 1",'0 2 0 0 "Offner Desktop"','0 0 0 0 0 0',f'{x} {y} {w} {h}',
                '"Camera-aligned grid"','""','""',f'0 {s:.17g} {wl:.17g} 0 {o:.17g} 0 {px:.17g} 0',
                f'{x+w} {y+h} 0 0 0 0 ""','0 0 0 0 0 0 0 0 0 0','1 0 0 0 0 0 0 0 0','0 ""','1 0','#']
        with path.open("x",encoding="utf-8",newline="\n") as handle:
            handle.write("\n".join(header)+"\n")
            for j,row in enumerate(height):
                handle.writelines(f"{x+i} {y+j} {v/1000:.17g}\n" if np.isfinite(v) else f"{x+i} {y+j} No Data\n" for i,v in enumerate(row))
            handle.write("#\n")
        tolerance=1e-9+np.max(np.abs(height[mask]))*1e-12
    else:
        raise ValueError("请选择 DAT 或标准 XYZ。");
    verified=read_measurement(path)
    if not np.array_equal(verified.mask,mask) or verified.origin!=tuple(origin) or np.max(np.abs(verified.height[mask]-height[mask]))>tolerance:
        raise ValueError("输出文件回读未通过。")
    metadata={**metadata,"pixel_origin":origin,"stored_step_mm":verified.pitch,"valid_pixels":int(mask.sum()),"readback_verified":True}
    sidecar.write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding="utf-8")
    return metadata
